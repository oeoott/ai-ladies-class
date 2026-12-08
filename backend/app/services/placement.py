
"""초기 학습 진단 결과 검증 및 난이도 판정."""

from ..schemas import Level, PlacementAnswer


# 현재 프론트엔드 Activities.jsx의 진단 문항과 동일
QUESTIONS = (
    ("joy", {"joy", "sad"}),
    ("surprise", {"anger", "surprise"}),
)


class InvalidPlacement(ValueError):
    """올바르지 않은 학습 진단 응답."""


def determine_level(
    answers: list[PlacementAnswer],
) -> Level:
    """문항별 응답을 검증하고 학습 난이도를 결정한다."""

    if len(answers) != len(QUESTIONS):
        raise InvalidPlacement(
            "모든 진단 문항에 답해 주세요."
        )

    needs_support = False

    for answer, (target, alternatives) in zip(
        answers,
        QUESTIONS,
    ):
        # 문항 및 순서 검증
        if answer.target != target:
            raise InvalidPlacement(
                "진단 문항을 확인해 주세요."
            )

        # 실제 문항에 없는 선택지 거부
        if any(
            pick not in alternatives
            for pick in answer.picks
        ):
            raise InvalidPlacement(
                "올바르지 않은 선택지가 포함되어 있어요."
            )

        # 마지막 선택이 정답이어야 문항 완료
        if not answer.picks or answer.picks[-1] != target:
            raise InvalidPlacement(
                "아직 완료하지 않은 진단 문항이 있어요."
            )

        # 정답 선택 이후의 불필요한 추가 응답 거부
        if target in answer.picks[:-1]:
            raise InvalidPlacement(
                "진단 응답 순서를 확인해 주세요."
            )

        # 힌트를 사용하거나 첫 시도에 정답을
        # 선택하지 못했다면 기본 난이도로 판정
        if answer.used_hint or len(answer.picks) > 1:
            needs_support = True

    return "basic" if needs_support else "expand"
