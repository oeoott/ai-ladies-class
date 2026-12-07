from datetime import date as Date
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

from .content import topic_ids


def _known_topic(value: str) -> str:
    if value not in topic_ids():
        raise ValueError("알 수 없는 감정이에요.")
    return value


# 감정 id. 목록은 content/emotions.json에서 읽으므로 감정을 추가해도 여기는 고치지 않는다.
TopicId = Annotated[str, AfterValidator(_known_topic)]
Level = Literal["basic", "expand"]
WalkStatus = Literal["inProgress", "completed", "stopped"]
InputMode = Literal["picture", "voice", "text"]


# ---------- 산책(하루 학습) ----------
class WalkStart(BaseModel):
    child_id: str
    topic_id: TopicId
    level: Level = "basic"
    day: Date | None = None  # 비우면 서버 날짜(한국 시간)
    review: bool = False  # 스티커판 복습이면 True (스티커 추가 없음)
    # 놀이 골라서 다시 하기: 오늘 산책을 마친 뒤(또는 다시 들어와서) 고른 놀이 하나만 한 번 더 (스티커 추가 없음)
    replay: bool = False
    replay_step: int | None = Field(default=None, ge=0, le=2)  # 0 감정 탐색, 1 표정 거울, 2 동화 놀이


def _now_iso() -> str:
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).isoformat()


class Walk(BaseModel):
    id: str
    child_id: str
    created_at: str = Field(default_factory=_now_iso)
    day: Date
    topic_id: TopicId
    level: Level
    review: bool
    replay: bool = False  # 놀이 골라서 다시 하기 (WalkStart.replay)
    replay_step: int | None = None
    step: int = 0  # 0 감정 탐색, 1 표정 거울, 2 동화
    status: WalkStatus = "inProgress"


class WalkComplete(BaseModel):
    walk: Walk
    sticker_given: bool
    sticker_count: int


class LearningProgress(BaseModel):
    """실제 학습 기록을 기반으로 계산한 산책 진행 상태."""

    walk_id: str

    emotion_completed: bool
    mirror_completed: bool
    story_completed: bool

    completed_steps: int = Field(ge=0, le=3)
    total_steps: int = 3

    progress_percent: int = Field(ge=0, le=100)

    ready_to_complete: bool

    missing_steps: list[str]


# ---------- 학습 1: 감정 탐색 ----------
class EmotionLesson(BaseModel):
    topic_id: TopicId
    label: str
    clue: str
    words: list[str]
    multiple: bool  # 확장 과제는 여러 개 선택


class EmotionAnswer(BaseModel):
    selected: list[str] = Field(min_length=1)
    used_hint: bool = False


class EmotionResult(BaseModel):
    correct: bool
    feedback: str | None = None


# ---------- 학습 2: 표정 거울 ----------
class MirrorLesson(BaseModel):
    topic_id: TopicId
    label: str
    motion: str


class MirrorRecord(BaseModel):
    """학습 2 기록. 영상·얼굴 특징·blendshape 값은 받지 않는다 (다른 칸을 보내면 422).
    score·stars 등은 AI 담당 기준으로 기기에서 계산한 결과만 받는다. 프론트는 지금 score null만 보낸다."""
    model_config = ConfigDict(extra="forbid")
    mode: Literal["camera", "touch"]
    score: float | None = Field(default=None, ge=0, le=100)  # AI 기준 확정 전에는 null
    skipped: bool = False
    score_version: str | None = Field(default=None, max_length=32, pattern=r"^[A-Za-z0-9._-]+$")  # 채점 기준 버전
    stars: int | None = Field(default=None, ge=0, le=3)
    tracked_sec: float | None = Field(default=None, ge=0, le=600)  # 얼굴을 따라간 시간(초)
    attempts: int | None = Field(default=None, ge=0, le=100)  # 연습 횟수
    end_reason: Literal["locked", "skipped", "cameraDenied", "exit"] | None = None  # 연습이 끝난 이유


# ---------- 학습 3: 동화 + 대화 ----------
class TaleAction(BaseModel):
    label: str
    expression: str
    title: str
    event: str
    line: str


class StoryLesson(BaseModel):
    topic_id: TopicId
    title: str
    pages: list[str]
    situation: str
    explanation: str
    actions: list[TaleAction]


class StoryActionPick(BaseModel):
    action_index: int = Field(ge=0)


class TalkStart(BaseModel):
    conversation_id: str
    ask: str
    choices: list[str]


class TalkTurnIn(BaseModel):
    """동화 대화 입력. 음성 원본 파일은 저장하지 않는다."""

    model_config = ConfigDict(extra="forbid")

    choice_index: int | None = Field(
        default=None,
        ge=0,
    )

    text: str | None = Field(
        default=None,
        max_length=200,
    )

    input_mode: InputMode = "picture"


class TalkTurnOut(BaseModel):
    reply: str
    finished: bool
    ask: str | None = None  # 다음 질문 (추가 대화)
    choices: list[str] | None = None
    fallback_to_picture: bool = False  # 인식 실패·차단 시 그림 선택으로 돌아감
    off_topic: bool = False  # 그림으로 돌아간 까닭이 모델의 '이야기 밖' 판단일 때만 true (화면이 한 번만 다시 묻는다)
    expression: str | None = None  # 친구 표정 (joy·surprise·sad·anger·neutral·fear·disgust). 없으면 화면이 정함
    resolved_by: str | None = None  # 친구 답을 정한 방법 (button·exact·llm·fallback). 화면 확인·기록용



# ---------- 보호자 계정 ----------

EMAIL_PATTERN = r"^[^@\s]+@[^@\s]+\.[^@\s]+$"


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: str = Field(
        max_length=254,
        pattern=EMAIL_PATTERN,
    )

    password: str = Field(
        min_length=8,
        max_length=128,
    )


class GuardianOut(BaseModel):
    id: str
    email: str
    email_verified: bool | None = None


class AuthOut(BaseModel):
    token: str
    guardian: GuardianOut


class SignupPendingOut(BaseModel):
    """이메일 인증을 기다리는 회원가입 응답."""

    email: str
    verification_required: bool = True
    message: str


class EmailVerificationIn(Credentials):
    """이메일 인증 요청."""

    # 메일로 받은 6자리 숫자 코드
    token: str = Field(
        pattern=r"^[0-9]{6}$",
    )


class EmailVerificationOut(BaseModel):
    """이메일 인증 및 재발송 결과."""

    message: str


class ForgotPasswordIn(BaseModel):
    """비밀번호 재설정 이메일 요청."""

    model_config = ConfigDict(extra="forbid")

    email: str = Field(
        max_length=254,
        pattern=EMAIL_PATTERN,
    )


class ResetPasswordIn(ForgotPasswordIn):
    """비밀번호 재설정 요청."""

    # 메일로 받은 6자리 숫자 코드
    token: str = Field(
        pattern=r"^[0-9]{6}$",
    )

    new_password: str = Field(
        min_length=8,
        max_length=128,
    )


class PasswordResetOut(BaseModel):
    """비밀번호 재설정 API 응답."""

    message: str



class ConsentItemsIn(BaseModel):
    """가입 동의 화면의 항목별 동의 (필수 둘은 true여야 한다)."""

    model_config = ConfigDict(extra="forbid")

    privacy: bool = Field(strict=True)  # [필수] 개인정보 수집·이용
    guardian: bool = Field(strict=True)  # [필수] 만 14세 미만 아동의 법정대리인 동의
    camera: bool = Field(default=False, strict=True)  # [선택] 카메라 사용
    azure_speech: bool = Field(default=False, strict=True)  # [선택] 음성 인식 Azure 전송


class ConsentItemOut(BaseModel):
    """항목 하나의 동의 여부와 기록 시각."""

    accepted: bool
    at: str | None = None


class GuardianConsentIn(BaseModel):
    """보호자 개인정보 수집 및 이용 동의 요청."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(
        min_length=1,
        max_length=64,
    )

    accepted: bool = Field(strict=True)

    # 가입 동의 화면에서 받은 항목별 동의. 없으면 예전처럼 전체 동의 한 줄만 남긴다.
    items: ConsentItemsIn | None = None


class GuardianConsentOut(BaseModel):
    """현재 보호자 동의 상태."""

    version: str

    accepted: bool

    accepted_at: str | None = None

    # 항목별 동의 (privacy, guardian, camera, azure_speech). 항목 없이 동의한 기록이면 None.
    items: dict[str, ConsentItemOut] | None = None

    # PRIVACY_CONSENT_REQUIRED 값. true면 동의 전에는 아이 프로필·학습 기록을 저장하지 않는다.
    required: bool = False



class GuardianConsentWithdrawIn(BaseModel):
    """개인정보 동의 철회 요청."""

    model_config = ConfigDict(extra="forbid")

    confirm: bool = Field(strict=True)


class GuardianConsentHistoryItem(BaseModel):
    """개별 동의 및 철회 이력."""

    version: str

    accepted: bool

    accepted_at: int | str | None = None

    withdrawn_at: str | None = None


class GuardianConsentHistoryOut(BaseModel):
    """보호자의 개인정보 동의 이력."""

    total: int = 0

    items: list[GuardianConsentHistoryItem] = Field(
        default_factory=list
    )



MediaConsentScope = Literal[
    "camera",
    "microphone",
    "azure_speech",
]


class MediaConsentIn(BaseModel):
    """개별 개인정보 처리 동의 요청."""

    model_config = ConfigDict(extra="forbid")

    version: str = Field(
        min_length=1,
        max_length=64,
    )

    accepted: bool = Field(strict=True)


class MediaConsentOut(BaseModel):
    """아동별 개별 동의 상태 및 사용 조건."""

    child_id: str

    version: str

    general_accepted: bool = False

    # 개별 동의 여부
    camera: bool = False
    microphone: bool = False
    azure_speech: bool = False

    # 동의 및 학습 환경 설정을 함께 확인한 결과
    camera_eligible: bool = False
    microphone_eligible: bool = False
    azure_speech_eligible: bool = False


class MediaConsentHistoryItem(BaseModel):
    """개별 동의 및 철회 이력."""

    version: str

    scope: MediaConsentScope

    accepted: bool

    recorded_at: str


class MediaConsentHistoryOut(BaseModel):
    """아동별 개별 동의 이력."""

    child_id: str

    total: int = 0

    items: list[MediaConsentHistoryItem] = Field(
        default_factory=list
    )


# ---------- 아이 프로필: 별명·출생 연도·캐릭터만 (실명·사진 없음) ----------
Character = Literal["lion", "rabbit", "bear"]  # 프론트 App.jsx의 숲 친구 id


def _check_nickname(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip()
    if not value:
        raise ValueError("별명을 입력해 주세요.")
    return value


def _check_birth_year(value: int | None) -> int | None:
    if value is None:
        return None
    this_year = Date.today().year
    if not this_year - 15 <= value <= this_year:
        raise ValueError("출생 연도를 확인해 주세요.")
    return value


class ChildIn(BaseModel):
    model_config = ConfigDict(extra="forbid")  # 다른 칸(이름, 사진 등)을 보내면 422
    nickname: str = Field(min_length=1, max_length=12)
    birth_year: int | None = None  # 선택
    character: Character = "lion"

    @field_validator("nickname")
    @classmethod
    def _nickname(cls, value):
        return _check_nickname(value)

    @field_validator("birth_year")
    @classmethod
    def _birth_year(cls, value):
        return _check_birth_year(value)


class ChildPatch(BaseModel):
    """보낸 칸만 바꾼다 (숲 친구 꾸미기 완료 → 별명·캐릭터)."""
    model_config = ConfigDict(extra="forbid")
    nickname: str | None = Field(default=None, min_length=1, max_length=12)
    birth_year: int | None = None
    character: Character | None = None

    @field_validator("nickname")
    @classmethod
    def _nickname(cls, value):
        return _check_nickname(value)

    @field_validator("birth_year")
    @classmethod
    def _birth_year(cls, value):
        return _check_birth_year(value)


class ChildOut(BaseModel):
    id: str
    nickname: str
    birth_year: int | None = None
    character: Character



class ChildLearningSettings(BaseModel):
    """아동별 학습 환경 설정."""

    model_config = ConfigDict(extra="forbid")

    # 음성 안내 및 효과음
    voice_enabled: bool = Field(
        default=True,
        strict=True,
    )

    sound_enabled: bool = Field(
        default=True,
        strict=True,
    )

    # 감각 자극 최소화
    reduced_motion: bool = Field(
        default=False,
        strict=True,
    )

    # 음성 처리 방식
    voice_provider: Literal[
        "device",
        "azure",
    ] = "device"

    # 카메라 및 마이크 활동 사용 설정
    camera_enabled: bool = Field(
        default=False,
        strict=True,
    )

    microphone_enabled: bool = Field(
        default=False,
        strict=True,
    )


class ChildSettingsOut(BaseModel):
    """아동별 학습 환경 설정 응답."""

    child_id: str

    settings: ChildLearningSettings = Field(
        default_factory=ChildLearningSettings
    )


class DeleteChildIn(BaseModel):
    """아동 프로필 삭제 요청."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(
        min_length=1,
        max_length=128,
    )

    confirm: bool = Field(
        strict=True,
    )


class DeletedChildCounts(BaseModel):
    """아동 프로필 삭제 결과."""

    children: int = 0
    walks: int = 0
    attempts: int = 0
    conversations: int = 0
    stickers: int = 0
    device_links: int = 0


class DeleteChildOut(BaseModel):
    """아동 프로필 및 관련 기록 삭제 응답."""

    child_id: str

    deleted: DeletedChildCounts



# ---------- 레벨 테스트 (준비 산책) ----------

MAX_PLACEMENT_PICKS = 256


class PlacementAnswer(BaseModel):
    """레벨 테스트 문항별 응답 기록."""

    model_config = ConfigDict(extra="forbid")

    target: TopicId

    picks: list[TopicId] = Field(
        min_length=1,
        max_length=MAX_PLACEMENT_PICKS,
    )

    used_hint: bool = Field(
        default=False,
        strict=True,
    )


class PlacementIn(BaseModel):
    """레벨 테스트 결과 저장 요청."""

    model_config = ConfigDict(extra="forbid")

    answers: list[PlacementAnswer] = Field(
        min_length=1,
        max_length=5,
    )

    # 기존 프론트엔드 호환성을 위해 유지한다.
    # 실제 저장 난이도는 서버에서 판정한다.
    level: Level


class PlacementOut(PlacementIn):
    """저장된 레벨 테스트 결과."""

    model_config = ConfigDict(extra="ignore")

    created_at: str


class PlacementHistoryItem(BaseModel):
    """개별 레벨 테스트 이력 요약."""

    id: str

    level: Level

    created_at: str


class PlacementHistoryOut(BaseModel):
    """아동별 레벨 테스트 이력."""

    child_id: str

    total: int = Field(ge=0)

    limit: int

    offset: int

    items: list[PlacementHistoryItem]


# ---------- 보호자 리포트 (대화 문장은 넣지 않음) ----------
class EmotionStat(BaseModel):
    topic_id: TopicId
    label: str
    answers: int
    correct: int
    accuracy: float | None  # 0~1, 기록이 없으면 null
    hint_used: int


class EmotionDetailStat(BaseModel):
    """감정 이미지 학습 상세 통계."""

    answered_walks: int = 0
    retried_walks: int = 0

    answers: int = 0
    correct: int = 0
    incorrect: int = 0
    ungraded: int = 0

    accuracy: float | None = None

    hint_used: int = 0
    hint_rate: float | None = None


class EmotionTopicDetail(EmotionDetailStat):
    """특정 난이도의 감정별 학습 통계."""

    topic_id: TopicId
    label: str


class EmotionLevelDetail(EmotionDetailStat):
    """난이도별 감정 이미지 학습 통계."""

    level: Level

    topics: list[EmotionTopicDetail] = Field(
        default_factory=list
    )



class MirrorStat(BaseModel):
    records: int
    camera: int
    touch: int
    camera_ratio: float | None
    touch_ratio: float | None



class MirrorScoreVersionStat(BaseModel):
    """동일한 AI 채점 버전의 표정 연습 점수 통계."""

    score_version: str | None = None

    scored_records: int = 0

    best_score: float | None = None
    average_score: float | None = None

    star_records: int = 0
    total_stars: int = 0
    average_stars: float | None = None


class MirrorEndReasonStat(BaseModel):
    """표정 연습 종료 사유별 통계."""

    locked: int = 0
    skipped: int = 0
    camera_denied: int = 0
    exit: int = 0
    unknown: int = 0


class MirrorDetailStat(BaseModel):
    """표정 연습 상세 통계."""

    records: int = 0
    recorded_walks: int = 0

    camera_records: int = 0
    touch_records: int = 0
    unknown_mode_records: int = 0

    camera_ratio: float | None = None
    touch_ratio: float | None = None

    skipped_records: int = 0

    scored_records: int = 0
    unscored_records: int = 0

    attempt_records: int = 0
    total_attempts: int = 0

    tracked_records: int = 0
    total_tracked_sec: float | None = None
    average_tracked_sec: float | None = None

    end_reasons: MirrorEndReasonStat = Field(
        default_factory=MirrorEndReasonStat
    )

    score_versions: list[MirrorScoreVersionStat] = Field(
        default_factory=list
    )


class MirrorTopicDetail(MirrorDetailStat):
    """감정별 표정 연습 상세 통계."""

    topic_id: TopicId
    label: str


class MirrorDetailOut(MirrorDetailStat):
    """전체 표정 연습 상세 통계."""

    topics: list[MirrorTopicDetail] = Field(
        default_factory=list
    )



class ResolvedCounts(BaseModel):
    """대화 턴을 무엇으로 정했는지: 보기 버튼, 보기와 같은 말, 모델(LLM), 그림으로 돌아감."""
    button: int = 0
    exact: int = 0
    llm: int = 0
    fallback: int = 0


class StoryStat(BaseModel):
    conversations: int
    turns: int  # 친구가 답한 턴 (fallback 제외)
    voice_turns: int
    voice_ratio: float | None  # 대화 턴 중 말로 답한 비율
    fallback_to_picture: int  # 그림 선택으로 돌아간 횟수
    blocked: int  # Content Safety 차단 횟수
    generation_limited: int = 0  # 하루 생성 호출 제한(DAILY_GENERATION_LIMIT)에 걸려 그림 선택으로 돌아간 횟수
    resolved_by: ResolvedCounts = Field(default_factory=ResolvedCounts)


class StoryInputStat(BaseModel):
    """성공적으로 응답한 대화의 입력 방식."""

    picture: int = 0
    voice: int = 0
    text: int = 0
    unknown: int = 0


class StoryResolutionStat(BaseModel):
    """대화 응답 처리 방식."""

    button: int = 0
    exact: int = 0
    llm: int = 0
    fallback: int = 0
    unknown: int = 0


class StoryEndReasonStat(BaseModel):
    """대화 종료 사유."""

    button: int = 0
    max_turns: int = 0
    not_ended: int = 0
    unknown: int = 0


class StoryDetailStat(BaseModel):
    """이야기 및 AI 대화 상세 통계."""

    action_records: int = 0
    action_walks: int = 0

    participating_walks: int = 0
    completed_activity_walks: int = 0

    conversations: int = 0
    answered_conversations: int = 0
    ended_conversations: int = 0
    ended_with_response: int = 0

    extra_conversations: int = 0
    extra_conversation_rate: float | None = None

    turns: int = 0
    average_turns: float | None = None

    input_modes: StoryInputStat = Field(
        default_factory=StoryInputStat
    )

    resolved_by: StoryResolutionStat = Field(
        default_factory=StoryResolutionStat
    )

    end_reasons: StoryEndReasonStat = Field(
        default_factory=StoryEndReasonStat
    )

    script_turns: int = 0
    llm_turns: int = 0
    generation_calls: int = 0

    fallback_to_picture: int = 0
    fallback_rate: float | None = None

    safety_blocked: int = 0
    generation_limited: int = 0


class StoryTopicDetail(StoryDetailStat):
    """감정 및 이야기별 학습 통계."""

    topic_id: TopicId
    label: str
    title: str


class StoryDetailOut(StoryDetailStat):
    """전체 이야기 및 AI 대화 통계."""

    topics: list[StoryTopicDetail] = Field(
        default_factory=list
    )



class WalkStat(BaseModel):
    completed: int  # 복습·다시 하기 제외
    reviews: int  # 복습으로 마친 산책
    replays: int = 0  # 놀이 골라서 다시 하기로 한 놀이 수 (시작한 것)


class LearningSummary(BaseModel):
    """보호자용 학습 참여 및 결과 집계."""

    # 학습 기간 및 참여 날짜
    period_days: int
    active_days: int
    reward_days: int

    # 일반 산책 상태
    walks_started: int
    walks_completed: int
    walks_stopped: int
    walks_in_progress: int
    completion_rate: float | None

    # 복습 산책
    review_walks_started: int
    review_walks_completed: int
    replay_walks_started: int = 0  # 놀이 골라서 다시 하기

    # 학습 1: 감정 탐색
    emotion_answers: int
    emotion_correct: int
    emotion_accuracy: float | None
    emotion_hint_used: int
    emotion_hint_rate: float | None

    # 학습 2: 표정 거울
    mirror_recorded_walks: int
    mirror_skipped_records: int
    mirror_exit_records: int
    mirror_scored_records: int

    # 학습 3: 동화 및 대화
    story_action_walks: int
    story_participating_walks: int
    story_turns: int


class Report(BaseModel):
    child_id: str
    from_day: Date
    to_day: Date

    walks: WalkStat
    emotion: list[EmotionStat]
    emotion_by_level: list[EmotionLevelDetail] = Field(
        default_factory=list
    )
    mirror: MirrorStat

    mirror_detail: MirrorDetailOut = Field(
        default_factory=MirrorDetailOut
    )
    story: StoryStat
    story_detail: StoryDetailOut = Field(
        default_factory=StoryDetailOut
    )
    sticker_days: list[str]

    # 신규 학습 요약 지표
    summary: LearningSummary



class DetailMetricChange(BaseModel):
    """개별 상세 지표의 이전·현재 값 및 변화량."""

    previous: int | float | None = None
    current: int | float | None = None
    delta: int | float | None = None

    delta_unit: Literal[
        "count",
        "percentage_point",
        "score",
        "seconds",
        "turns",
    ] = "count"


class DetailMetricGroup(BaseModel):
    """학습 지표 및 채점 버전별 비교 결과."""

    metrics: dict[str, DetailMetricChange] = Field(
        default_factory=dict
    )

    score_versions: dict[
        str, dict[str, DetailMetricChange]
    ] = Field(default_factory=dict)


class ActivityDetailChange(DetailMetricGroup):
    """학습 활동 전체 및 감정별 변화."""

    topics: dict[str, DetailMetricGroup] = Field(
        default_factory=dict
    )


class LearningDetailChange(BaseModel):
    """학습 1·2·3 상세 통계의 기간 비교."""

    emotion_by_level: dict[
        str, ActivityDetailChange
    ] = Field(default_factory=dict)

    mirror: ActivityDetailChange = Field(
        default_factory=ActivityDetailChange
    )

    story: ActivityDetailChange = Field(
        default_factory=ActivityDetailChange
    )


class ReportActivityDetails(BaseModel):
    """개별 기간의 학습 활동 상세 통계."""

    emotion_by_level: list[EmotionLevelDetail] = Field(
        default_factory=list
    )

    mirror_detail: MirrorDetailOut = Field(
        default_factory=MirrorDetailOut
    )

    story_detail: StoryDetailOut = Field(
        default_factory=StoryDetailOut
    )


class ReportPeriod(BaseModel):
    from_day: Date
    to_day: Date
    summary: LearningSummary

    details: ReportActivityDetails | None = None


class TrendPeriod(ReportPeriod):
    """주간 또는 월간 학습 추이."""

    partial: bool


class LearningChange(BaseModel):
    """현재 기간과 이전 기간의 학습 지표 차이."""

    active_days: int
    reward_days: int

    walks_started: int
    walks_completed: int

    completion_rate_pp: float | None

    emotion_accuracy_pp: float | None
    emotion_hint_rate_pp: float | None

    mirror_recorded_walks: int

    story_action_walks: int
    story_participating_walks: int
    story_turns: int



class ReportNarrative(BaseModel):
    participation: str
    emotion: str
    mirror: str
    story: str

    comparison: list[str]

    notice: str

    details: list[str] = Field(
        default_factory=list
    )


class ReportTrends(BaseModel):
    """기간별 학습 변화 및 비교 리포트."""

    child_id: str

    unit: Literal["week", "month"]

    current: ReportPeriod
    previous: ReportPeriod

    change: LearningChange

    periods: list[TrendPeriod]

    narrative: ReportNarrative

    detail_change: LearningDetailChange | None = None


class MonthWalks(BaseModel):
    month: str  # "2026-11"
    walks: int  # 그 달에 산책한 날 수 (스티커 받은 날, 대시보드 달력과 같은 기준)


class MonthlyReport(BaseModel):
    child_id: str
    months: list[MonthWalks]  # 오래된 달부터, 마지막이 to


# ---------- 기기 기록 연결 ----------
# 프론트 App.jsx deviceChildId(): 'device-' + crypto.randomUUID() (UUID v4). 짐작하기 어려운 id만 연결을 받는다.
DEVICE_ID_PATTERN = r"^device-[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$"


class LinkDeviceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    device_child_id: str = Field(pattern=DEVICE_ID_PATTERN)


class MovedCounts(BaseModel):
    walks: int = 0
    attempts: int = 0
    conversations: int = 0
    stickers: int = 0  # 프로필로 옮긴 스티커
    stickers_merged: int = 0  # 프로필에 같은 날짜가 있어 하나로 합친 스티커


class LinkDeviceOut(BaseModel):
    child_id: str
    device_child_id: str
    moved: MovedCounts


class TodayWalk(BaseModel):
    walk: Walk | None  # 오늘(한국 날짜) 진행 중인 가장 최근 산책, 없으면 null


class TalkStartIn(BaseModel):
    """대화 시작 (선택). 숲 친구 id, 행동 번호 또는 블록 성 장면을 받는다."""
    model_config = ConfigDict(extra="forbid")
    character: Character = "lion"
    action_index: int | None = Field(default=None, ge=0)  # 없으면 story_action 기록의 마지막 행동
    castle_stage: Literal["cheer", "feeling"] | None = None


class DeleteAccountIn(BaseModel):
    """탈퇴: 비밀번호를 다시 받아 확인한다."""
    model_config = ConfigDict(extra="forbid")
    password: str = Field(min_length=1, max_length=128)


class DeletedCounts(BaseModel):
    children: int = 0
    device_links: int = 0
    walks: int = 0
    attempts: int = 0
    conversations: int = 0
    stickers: int = 0


class DeleteAccountOut(BaseModel):
    deleted: DeletedCounts


# ---------- 보호자 리포트 이메일 발송 ----------

class ReportEmailIn(BaseModel):
    """보호자 학습 리포트 이메일 발송 요청."""

    model_config = ConfigDict(extra="forbid")

    from_day: Date
    to_day: Date


class ReportEmailOut(BaseModel):
    """리포트 이메일 발송 결과."""

    status: Literal["sent"] = "sent"

    from_day: Date
    to_day: Date

    message: str


# ---------- 리포트 이메일 설정 및 발송 이력 ----------

class ReportEmailSettingsIn(BaseModel):
    """정기 학습 리포트 수신 설정."""

    model_config = ConfigDict(extra="forbid")

    enabled: bool = Field(strict=True)

    frequency: Literal["weekly", "monthly"]


class ReportEmailSettingsOut(BaseModel):
    """현재 정기 리포트 수신 설정."""

    child_id: str

    enabled: bool = False

    frequency: Literal["weekly", "monthly"] = "weekly"

    updated_at: str | None = None


class ReportEmailHistoryItem(BaseModel):
    """개별 리포트 이메일 발송 이력."""

    id: str
    child_id: str

    source: Literal["manual", "automatic"]

    from_day: Date
    to_day: Date

    requested_at: int

    finished_at: int | None = None

    status: Literal["pending", "sent", "failed"]


class ReportEmailHistoryOut(BaseModel):
    """최근 리포트 이메일 발송 이력."""

    child_id: str

    items: list[ReportEmailHistoryItem]
