
"""이메일 인증, 비밀번호 재설정, 리포트 발송을 위한 공통 서비스."""

import smtplib
import ssl
from email.message import EmailMessage

from .. import config


SMTP_TIMEOUT = 10


class EmailUnavailable(RuntimeError):
    """이메일 발송 환경이 설정되지 않은 경우."""


class EmailDeliveryError(RuntimeError):
    """이메일 발송에 실패한 경우."""


def enabled() -> bool:
    """이메일 발송 기능 활성화 여부."""
    return config.settings.email_enabled


def send_email(
    recipient: str,
    subject: str,
    body: str,
) -> None:
    """TLS 기반 SMTP를 이용해 이메일을 발송한다."""

    settings = config.settings

    if not settings.email_enabled:
        raise EmailUnavailable(
            "이메일 발송 기능이 설정되지 않았어요."
        )

    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)

    context = ssl.create_default_context()

    try:
        if settings.smtp_port == 465:
            # SSL 연결
            connection = smtplib.SMTP_SSL(
                settings.smtp_host,
                settings.smtp_port,
                timeout=SMTP_TIMEOUT,
                context=context,
            )
        else:
            # STARTTLS 연결
            connection = smtplib.SMTP(
                settings.smtp_host,
                settings.smtp_port,
                timeout=SMTP_TIMEOUT,
            )

        with connection as server:
            if settings.smtp_port != 465:
                server.ehlo()
                server.starttls(context=context)
                server.ehlo()

            server.login(
                settings.smtp_username,
                settings.smtp_password,
            )

            refused = server.send_message(message)

            if refused:
                raise EmailDeliveryError(
                    "이메일을 보내지 못했어요."
                )

    except (smtplib.SMTPException, OSError):
        # 인증 정보나 외부 서버 오류를 사용자에게 노출하지 않는다.
        raise EmailDeliveryError(
            "이메일을 보내지 못했어요."
        ) from None
