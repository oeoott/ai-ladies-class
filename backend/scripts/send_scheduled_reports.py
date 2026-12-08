
"""정기 학습 리포트 배치 실행.

backend 디렉터리에서 실행한다.

대상 확인:
    python scripts/send_scheduled_reports.py

실제 발송:
    python scripts/send_scheduled_reports.py --send
"""

import argparse
import json
import sys

from pathlib import Path

sys.path.insert(
    0,
    str(Path(__file__).resolve().parent.parent),
)

from app import config
from app.services import email
from app.services.report_scheduler import run_due
from app.store import build_store


def main(argv: list[str] | None = None) -> int:

    parser = argparse.ArgumentParser(
        description="마음숲 정기 학습 리포트 발송"
    )

    parser.add_argument(
        "--send",
        action="store_true",
        help="실제 이메일 발송",
    )

    args = parser.parse_args(argv)

    # 별도 프로세스에서는 API 서버의 MemoryStore를
    # 공유할 수 없으므로 영속 저장소만 사용한다.
    if config.settings.store != "cosmos":
        parser.error(
            "정기 발송은 STORE=cosmos 환경에서 실행해야 합니다."
        )

    if args.send and not email.enabled():
        parser.error(
            "SMTP 발송 설정이 필요합니다."
        )

    store = build_store(
        config.settings
    )

    stats = run_due(
        store,
        dry_run=not args.send,
    )

    print(
        json.dumps(
            {
                "mode": (
                    "send"
                    if args.send
                    else "dry-run"
                ),
                **stats,
            },
            ensure_ascii=False,
            indent=2,
        )
    )

    # 실패 또는 결과 미확정 상태를 작업 실행 환경에 알린다.
    return int(
        stats["failed"] > 0
        or stats["pending"] > 0
    )


if __name__ == "__main__":
    raise SystemExit(main())
