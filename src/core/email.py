import httpx
from loguru import logger

from src.core.config import settings
from src.core.exceptions import ServiceUnavailableError

BREVO_EMAIL_URL = "https://api.brevo.com/v3/smtp/email"
RESEND_EMAIL_URL = "https://api.resend.com/emails"


async def _send_email(
    *,
    to_email: str,
    subject: str,
    text_body: str,
    html_body: str,
    dev_log_message: str,
) -> None:
    """Deliver an email via console (dev), Brevo, or Resend HTTPS API."""
    provider = settings.EMAIL_PROVIDER

    if provider == "console":
        logger.info(dev_log_message)
        return

    if provider == "brevo":
        if not settings.BREVO_API_KEY:
            raise ServiceUnavailableError(
                "Email service is not configured. Set BREVO_API_KEY in environment.",
                error_code="email_not_configured",
            )
        payload = {
            "sender": {
                "name": settings.EMAIL_FROM_NAME,
                "email": settings.EMAIL_FROM,
            },
            "to": [{"email": to_email}],
            "subject": subject,
            "htmlContent": html_body,
            "textContent": text_body,
        }
        headers = {
            "api-key": settings.BREVO_API_KEY,
            "accept": "application/json",
            "content-type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(BREVO_EMAIL_URL, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            logger.error(f"Brevo email request failed for {to_email}: {exc}")
            raise ServiceUnavailableError(
                "Unable to send email right now. Please try again later.",
                error_code="email_delivery_failed",
            ) from exc

        if resp.status_code not in (200, 201, 202):
            logger.error(
                f"Brevo returned {resp.status_code} for {to_email}: {resp.text}"
            )
            raise ServiceUnavailableError(
                "Unable to send email right now. Please try again later.",
                error_code="email_delivery_failed",
            )
        return

    if provider == "resend":
        if not settings.RESEND_API_KEY:
            raise ServiceUnavailableError(
                "Email service is not configured. Set RESEND_API_KEY in environment.",
                error_code="email_not_configured",
            )
        payload = {
            "from": f"{settings.EMAIL_FROM_NAME} <{settings.EMAIL_FROM}>",
            "to": [to_email],
            "subject": subject,
            "html": html_body,
            "text": text_body,
        }
        headers = {
            "Authorization": f"Bearer {settings.RESEND_API_KEY}",
            "Content-Type": "application/json",
        }
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.post(RESEND_EMAIL_URL, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            logger.error(f"Resend email request failed for {to_email}: {exc}")
            raise ServiceUnavailableError(
                "Unable to send email right now. Please try again later.",
                error_code="email_delivery_failed",
            ) from exc

        if resp.status_code not in (200, 201, 202):
            logger.error(
                f"Resend returned {resp.status_code} for {to_email}: {resp.text}"
            )
            raise ServiceUnavailableError(
                "Unable to send email right now. Please try again later.",
                error_code="email_delivery_failed",
            )


def _build_otp_html(title: str, intro: str, otp_code: str) -> str:
    return (
        "<div style='font-family:sans-serif;max-width:480px;margin:0 auto;padding:24px;'>"
        f"<h2 style='color:#0F7E51;margin-bottom:12px;'>{title}</h2>"
        f"<p style='color:#334155;font-size:14px;'>{intro}</p>"
        "<div style='margin:20px 0;padding:16px;background:#F4F7F6;border-radius:12px;"
        f"text-align:center;font-size:28px;font-weight:700;letter-spacing:6px;color:#0E2D2E;'>{otp_code}</div>"
        f"<p style='color:#64748B;font-size:12px;'>This code expires in {settings.OTP_EXPIRE_MINUTES} minutes.</p>"
        "</div>"
    )


async def send_verification_otp_email(to_email: str, otp_code: str) -> None:
    """Send a 6-digit registration verification code."""
    await _send_email(
        to_email=to_email,
        subject="Your SpendWise verification code",
        text_body=(
            f"Your SpendWise verification code is: {otp_code}\n\n"
            f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes. "
            "If you did not request this, you can safely ignore this email."
        ),
        html_body=_build_otp_html(
            "Verify your SpendWise email",
            "Use the 6-digit code below to verify your email address:",
            otp_code,
        ),
        dev_log_message=(
            f"[DEV EMAIL] Verification OTP for {to_email}: {otp_code} "
            f"(expires in {settings.OTP_EXPIRE_MINUTES} min)"
        ),
    )


async def send_password_reset_otp_email(to_email: str, otp_code: str) -> None:
    """Send a 6-digit password reset code."""
    await _send_email(
        to_email=to_email,
        subject="Reset your SpendWise password",
        text_body=(
            f"Your SpendWise password reset code is: {otp_code}\n\n"
            f"This code expires in {settings.OTP_EXPIRE_MINUTES} minutes. "
            "If you did not request a password reset, you can safely ignore this email."
        ),
        html_body=_build_otp_html(
            "Reset your SpendWise password",
            "Use the 6-digit code below to set a new password for your account:",
            otp_code,
        ),
        dev_log_message=(
            f"[DEV EMAIL] Password Reset OTP for {to_email}: {otp_code} "
            f"(expires in {settings.OTP_EXPIRE_MINUTES} min)"
        ),
    )
