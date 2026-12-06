"""학습 3 대화 엔진. 프롬프트·응답 해석·말투 기준은 prompts.py (AI 담당), 여기는 순서·시간·안전·기록이다.

한 턴 (resolved_by: 친구 답을 무엇으로 정했는지, 대화 기록과 리포트에 남긴다)
- 보기 버튼(choice_index, input_mode picture)                      → 대본 답 (button)
- 기기에서 알아들은 말이 보기와 같음(choice_index, input_mode voice) → 대본 답 (exact)
- 말·글(text): 명확한 욕설·단독 불명확 발화는 그림 선택, 위협은 안전 서비스와 모델이 문맥으로 판단, 그 밖은 mask_pii → safety.check(입력 기준)
    → 보기와 글자가 같으면: 모델이 없을 때만 바로 대본 답 (exact). 모델이 있으면 모델에게 묻고, 실패하면 대본 답
    → PII 정책 확인(_may_send): AI_SAFETY_REQUIRED인데 Azure PII로 가리지 못했으면 그림 선택
    → 하루 호출 예약(store.reserve_generation) → Azure OpenAI(JSON) → prompts.parse (형식이 틀리면 TURN_TIMEOUT 안에서 한 번 다시)
      모델 문맥: 고른 행동과 결과(conv["actions"]), 이전 턴의 마스킹된 말과 답(conv["turns"])
      → prompts.resolve: 모델이 아이 말에 맞춰 쓴 답(보기와 같은 뜻이어도), 없으면 그 보기의 대본 답 → 모델 말은 safety.check(출력 기준) (llm)
- 중간에 막히거나 실패하면 그림 선택으로 돌아간다 (fallback). 한 턴의 외부 호출 전체는 TURN_TIMEOUT초.
- 저장·로그에는 마스킹된 문장만 남긴다. 그림으로 돌아간 턴은 문장 없이 resolved_by만 남긴다.
- Content Safety에 막히면 conv["safety"]에 차단 여부와 범주만 남긴다.
"""
import logging
import unicodedata

from .. import config
from ..content import friend_name, tales
from . import azure, prompts, safety

log = logging.getLogger("maeum.conversation")

MAX_TURNS = 2  # 기본 대화 1회 + 추가 대화 1회 (프론트 흐름과 동일)
TURN_TIMEOUT = 7.0  # 한 턴의 외부 호출 전체 제한 (프론트 대화 제한 8초보다 짧게, 첫 호출 지연 감안)
FORMAT_TRIES = 2  # 형식이 틀리면 한 번 다시 (마감 안에서만)
# Azure OpenAI v1 API: {리소스 루트}/openai/v1/chat/completions, 본문의 model = 배포 이름. 날짜형 api-version은 붙이지 않는다.
CHAT_PATH = "/openai/v1/chat/completions"


def chat_url(endpoint: str) -> str:
    """AZURE_OPENAI_ENDPOINT가 리소스 루트든 .../openai·.../openai/v1이든 같은 주소로 (경로 중복 방지)."""
    root = endpoint.rstrip("/")
    for tail in ("/openai/v1", "/openai"):
        if root.endswith(tail):
            root = root[: -len(tail)]
    return root + CHAT_PATH
RESOLVED_BY = ("button", "exact", "llm", "fallback")

CASTLE_TALE = {
    "title": "블록 성 쌓기",
    "pages": ["{친구}와 아이가 힘을 합쳐 블록 성을 쌓는다."],
    "situation": "첫 장면에서는 마지막 블록을 올리기 전이고, 둘째 장면에서는 성을 완성한 뒤다.",
    "explanation": "아이는 먼저 친구에게 응원을 건네고, 성을 완성한 뒤 자기 기분을 이야기한다.",
    "actions": [],
    "talk": {
        "ask": "마지막 블록을 쌓을 수 있게 응원해 줄래?",
        "choices": ["할 수 있어!", "천천히 올려 봐!"],
        "replies": ["응원해 줘서 고마워!", "그래, 천천히 올려 볼게!"],
        "again": "블록 성이 완성됐어! 너는 지금 기분이 어때?",
        "extra": ["기뻐!", "그냥 그래."],
        "ends": ["완성해서 기쁘구나!", "그런 기분이 들었구나."],
    },
}


def talk_tale(conv: dict) -> dict:
    return CASTLE_TALE if conv.get("castle") else tales()[conv["topic_id"]]


def opening(topic_id: str) -> tuple[str, list[str]]:
    talk = tales()[topic_id]["talk"]
    return talk["ask"], talk["choices"]


def _script(talk: dict, turn: int) -> tuple[list[str], list[str], list]:
    if turn == 0:
        return talk["choices"], talk["replies"], talk.get("replyExpressions") or []
    return talk["extra"], talk["ends"], talk.get("endExpressions") or []


def _plain(text: str) -> str:
    """글자와 숫자만 (프론트 StoryVoice의 normalize와 같은 규칙)."""
    return "".join(ch for ch in unicodedata.normalize("NFKC", text) if ch.isalnum()).lower()


def _match_text(text: str, choices: list[str]) -> int | None:
    """띄어쓰기·문장부호를 빼고 보기와 글자가 같으면 그 번호. 뜻으로 맞추는 것은 모델이 한다."""
    said = _plain(text)
    for i, choice in enumerate(choices):
        if said and said == _plain(choice):
            return i
    return None


def generated_on(conversations: list[dict], day: str) -> int:
    """그 아이의 대화들에서 day(한국 날짜)에 한 모델 호출 수."""
    return sum(c.get("generated", {}).get(day, 0) for c in conversations)


def _may_call(conv: dict, day: str, used_today: int, reserve=None) -> bool:
    """비용 제한(prompts.DAILY_GENERATION_LIMIT). 부를 수 있으면 이번 호출을 conv["generated"][day]에 센다.
    reserve: 아이·날짜별 카운터를 한 번에 확인하고 늘리는 함수 (store.reserve_generation). 동시에 와도 넘지 않는다.
    없으면 used_today(그 아이 대화들의 generated 합)로 판단한다 (이전 방식, 동시 요청에 약함)."""
    allowed = reserve() if reserve is not None else used_today < prompts.DAILY_GENERATION_LIMIT
    if not allowed:
        conv["limited"] = conv.get("limited", 0) + 1
        log.info("하루 생성 호출 제한에 걸림")
        return False
    counts = conv.setdefault("generated", {})
    counts[day] = counts.get(day, 0) + 1
    return True


def model_context(conv: dict) -> dict:
    """모델에 넘길 문맥: 고른 행동 번호들과 이전 턴(마스킹된 말·답, 그림으로 돌아간 턴 제외)."""
    history = [{"said": t["said"], "reply": t["reply"]} for t in conv.get("turns", [])
               if t.get("said") and t.get("reply")]
    return {"actions": list(conv.get("actions") or []), "history": history}


def _may_send(pii_by_azure: bool) -> bool:
    """PII 정책: AI_SAFETY_REQUIRED이면 Azure PII로 가린 말만 모델에 보낸다.
    아니면(로컬·시연) Azure가 없거나 실패해도 로컬 규칙으로 가린 말을 보낸다."""
    if pii_by_azure or not config.settings.ai_safety_required:
        return True
    log.warning("Azure AI Language PII로 가리지 못함, AI_SAFETY_REQUIRED라 모델을 부르지 않음")
    return False


def _ask_model(conv: dict, turn: int, said: str, deadline: float, day: str, generated_today: int,
               reserve=None) -> dict | None:
    """Azure OpenAI에 묻고 prompts.parse를 통과한 응답을 돌려준다. 키가 없거나 제한·실패·형식 오류면 None.
    형식이 틀리면 마감 안에서 한 번 더 묻는다 (azure.post_json이 마감을 넘기면 실패)."""
    s = config.settings
    if not s.openai_enabled:
        return None
    messages = prompts.build_messages(talk_tale(conv), turn, friend_name(conv.get("friend")), said,
                                      model_context(conv), castle=bool(conv.get("castle")))
    for attempt in range(FORMAT_TRIES):
        if not _may_call(conv, day, generated_today + attempt, reserve):
            return None
        try:
            data = azure.post_json(
                chat_url(s.openai_endpoint),
                {"api-key": s.openai_key},
                {"model": s.openai_deployment, "messages": messages, **prompts.GENERATION},
                deadline,
            )
            if data["choices"][0].get("finish_reason") == "content_filter":  # 모델 답이 Azure 필터에 걸림
                _filtered(conv, "output")
                return None
            output = prompts.parse(data["choices"][0]["message"]["content"])
        except Exception as error:
            if _is_content_filter(error):  # 아이 입력(프롬프트)이 Azure 필터에 걸림 (HTTP 400 content_filter)
                _filtered(conv, "input")
                return None
            log.warning("Azure OpenAI 실패: %s", type(error).__name__)
            return None
        if output is not None:
            return output
        log.info("모델 응답 형식이 맞지 않음 (%d번째)", attempt + 1)
    return None


FILTER = "AzureOpenAIContentFilter"  # 안전 기록의 범주 이름 (Content Safety 범주와 구분)


def _is_content_filter(error: Exception) -> bool:
    """Azure OpenAI가 프롬프트를 필터로 막으면 HTTP 400과 error.code content_filter를 돌려준다."""
    response = getattr(error, "response", None)
    if response is None or getattr(response, "status_code", None) != 400:
        return False
    try:
        body = response.json()
    except Exception:
        return False
    return isinstance(body, dict) and (body.get("error") or {}).get("code") == "content_filter"


def _filtered(conv: dict, where: str) -> None:
    """Foundry(Azure OpenAI) 콘텐츠 필터 차단: 문장 없이 차단 여부·범주·어느 쪽인지만 남긴다."""
    log.info("Azure OpenAI 콘텐츠 필터 차단 (%s)", where)
    conv.setdefault("safety", []).append({"blocked": True, "categories": [FILTER], "where": where})


def _safe(conv: dict, text: str, max_severity: int, deadline: float) -> bool:
    allowed, categories = safety.check(text, max_severity, deadline)
    if not allowed:
        conv.setdefault("safety", []).append({"blocked": True, "categories": categories})
    return allowed


def take_turn(conv: dict, choice_index: int | None, text: str | None, input_mode: str = "picture",
              day: str = "", generated_today: int = 0, reserve=None) -> dict:
    """day: 오늘(한국 날짜), generated_today: 그 아이가 오늘 이미 모델을 부른 수 (generated_on, reserve가 없을 때만).
    reserve: 모델을 한 번 부를 때마다 하루 제한을 확인하고 세는 함수 (store.reserve_generation을 묶은 것).
    돌려주는 값: {"reply", "expression", "said", "resolved_by"} 또는 {"fallback": True, "choices", "resolved_by": "fallback"}
    (+ "off_topic": 모델이 이야기 밖이라고 판단했을 때 True)."""
    turn = conv["turn"]
    tale = talk_tale(conv)
    talk = tale["talk"]
    choices, lines, expressions = _script(talk, turn)

    def script(index: int, resolved_by: str, said: str | None = None) -> dict:
        return {"reply": lines[index], "expression": expressions[index] if index < len(expressions) else None,
                "said": said if said is not None else choices[index], "resolved_by": resolved_by}

    def fallback() -> dict:
        return {"fallback": True, "choices": choices, "resolved_by": "fallback"}

    if choice_index is not None:
        if choice_index >= len(choices):
            return fallback()
        return script(choice_index, "exact" if input_mode == "voice" else "button")
    if not text:
        return fallback()

    redirect = safety.input_redirect_reason(text)
    if redirect:
        if redirect != "Unclear":
            conv.setdefault("safety", []).append({"blocked": True, "categories": [redirect]})
        return {**fallback(), "off_topic": bool(conv.get("castle") and redirect == "Unclear")}

    deadline = azure.deadline_in(TURN_TIMEOUT)
    masked, pii_by_azure = safety.mask_pii_checked(text, deadline)  # 이후로는 마스킹된 문장만 쓴다
    if not _safe(conv, masked, prompts.INPUT_MAX_SEVERITY, deadline):
        return fallback()
    # 보기와 글자가 같은 말: 모델이 없을 때만 바로 대본 답. 모델이 있으면 아이 말에 맞춘 답을 모델에게 받는다.
    index = None if conv.get("castle") else _match_text(masked, choices)
    if index is not None and not config.settings.openai_enabled:
        return script(index, "exact")
    if not _may_send(pii_by_azure):
        return script(index, "exact") if index is not None else fallback()

    output = _ask_model(conv, turn, masked, deadline, day, generated_today, reserve)
    resolved = prompts.resolve(tale, turn, output)
    if conv.get("castle") and resolved is not None and not resolved["generated"]:
        resolved = None
    if resolved is not None and resolved["generated"] and not _safe(conv, resolved["reply"], prompts.OUTPUT_MAX_SEVERITY, deadline):
        resolved = None
    if resolved is None:
        if output is not None:
            log.info("모델 응답으로 답을 정하지 못함 (이야기 밖이거나 검사 불통과)")
        off_topic = bool(output and output.get("offTopic"))
        if index is not None and not off_topic:  # 모델이 실패해도 보기와 글자가 같은 말은 그 대본 답
            return script(index, "exact")
        # 모델이 분명히 '이야기 밖'이라고 한 때만 표시한다. 화면은 이때만 한 번 다시 묻고, 나머지는 대본으로 받아 준다.
        return {**fallback(), "off_topic": off_topic}
    return {"reply": resolved["reply"], "expression": resolved["expression"], "said": masked, "resolved_by": "llm",
            "prompt_version": prompts.PROMPT_VERSION, "generated": resolved["generated"]}
