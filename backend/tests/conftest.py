
import pytest

from app import config, store
from app.routers import auth as auth_router
from app.services import azure
from app.services.rate_limit import PasswordAttemptLimiter


class RealAzureCalled(BaseException):
    """서비스 코드의 except Exception에 잡히지 않도록 BaseException을 쓴다."""


@pytest.fixture(autouse=True)
def no_real_azure(monkeypatch):
    """테스트마다 독립적인 환경을 구성하고 실제 Azure 호출을 차단한다."""

    monkeypatch.setattr(config, "settings", config.Settings())
    monkeypatch.setattr(store, "_store", None)

    # 테스트마다 새로운 인증 시도 제한 객체 사용
    monkeypatch.setattr(
        auth_router,
        "limiter",
        PasswordAttemptLimiter(),
    )

    def blocked(*args, **kwargs):
        raise RealAzureCalled(
            "테스트에서 실제 Azure 호출이 일어났어요."
        )

    monkeypatch.setattr(azure, "post_json", blocked)
    monkeypatch.setattr(azure._client, "post", blocked)
