from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.core.config import settings
from src.db.session import get_db_session
from src.services.auth_service import AuthService
from tests.test_google_oauth import (
    FakeAsyncSession,
    InMemoryEmailOtpRepo,
    InMemoryUserRepo,
)


@pytest.fixture
def otp_test_env(monkeypatch):
    session = FakeAsyncSession()
    user_repo = InMemoryUserRepo()
    otp_repo = InMemoryEmailOtpRepo()
    sent_emails: list[tuple[str, str]] = []

    async def _fake_send_otp(to_email: str, otp_code: str):
        sent_emails.append((to_email, otp_code))

    async def _override_get_db():
        yield session

    def _service_init(self, db):
        self.db = db
        self.user_repository = user_repo
        self.email_otp_repository = otp_repo

    monkeypatch.setattr("src.services.auth_service.send_verification_otp_email", _fake_send_otp)
    monkeypatch.setattr("src.services.auth_service.send_password_reset_otp_email", _fake_send_otp)
    monkeypatch.setattr(AuthService, "__init__", _service_init)
    app.dependency_overrides[get_db_session] = _override_get_db
    try:
        yield TestClient(app), user_repo, otp_repo, sent_emails
    finally:
        app.dependency_overrides.clear()


def test_register_rejects_malformed_email_syntax(otp_test_env):
    client, user_repo, _, _ = otp_test_env

    for bad_email in ("not-an-email", "missing-domain@", "@no-local.com"):
        resp = client.post(
            "/api/v1/auth/register",
            json={"email": bad_email, "password": "StrongPass123"},
        )
        assert resp.status_code == 422
        assert resp.json()["error_code"] == "validation_error"

    assert len(user_repo.users) == 0


def test_register_requires_otp_before_login_and_logs_in_on_verify(otp_test_env):
    client, user_repo, _, sent_emails = otp_test_env

    reg_resp = client.post(
        "/api/v1/auth/register",
        json={"email": "alice@gmail.com", "password": "StrongPass123"},
    )
    assert reg_resp.status_code == 201
    assert reg_resp.json()["verification_required"] is True
    assert settings.ACCESS_COOKIE_NAME not in reg_resp.cookies
    assert len(sent_emails) == 1
    otp_code = sent_emails[0][1]
    assert len(otp_code) == 6 and otp_code.isdigit()

    # Cannot log in before verifying OTP
    unverified_login = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@gmail.com", "password": "StrongPass123"},
    )
    assert unverified_login.status_code == 403
    assert unverified_login.json()["error_code"] == "email_not_verified"

    # Verify with OTP -> marks verified and sets HttpOnly cookie
    verify_resp = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": "alice@gmail.com", "otp": otp_code},
    )
    assert verify_resp.status_code == 200
    assert settings.ACCESS_COOKIE_NAME in verify_resp.cookies
    assert user_repo.users[0].is_email_verified is True

    # Normal login now succeeds
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@gmail.com", "password": "StrongPass123"},
    )
    assert login_resp.status_code == 200


def test_otp_max_attempts_and_resend_cooldown_recovery(otp_test_env):
    client, _, otp_repo, sent_emails = otp_test_env

    client.post(
        "/api/v1/auth/register",
        json={"email": "bob@gmail.com", "password": "StrongPass123"},
    )
    first_otp = sent_emails[0][1]
    wrong_otp = "000000" if first_otp != "000000" else "999999"

    # Wrong attempts before max limit return clear error message
    for _ in range(settings.OTP_MAX_ATTEMPTS - 1):
        resp = client.post(
            "/api/v1/auth/verify-otp",
            json={"email": "bob@gmail.com", "otp": wrong_otp},
        )
        assert resp.status_code == 400
        assert resp.json()["error_code"] == "invalid_otp"
        assert "Incorrect verification code" in resp.json()["detail"]

    # Final wrong attempt at limit cancels the OTP
    max_resp = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": "bob@gmail.com", "otp": wrong_otp},
    )
    assert max_resp.status_code == 400
    assert max_resp.json()["error_code"] == "otp_max_attempts_exceeded"
    assert otp_repo.otps[0].consumed_at is not None

    # Even the real first OTP no longer works after cancellation
    after_lock = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": "bob@gmail.com", "otp": first_otp},
    )
    assert after_lock.status_code == 400

    # Immediate resend is blocked by 60s cooldown
    too_soon = client.post(
        "/api/v1/auth/resend-otp",
        json={"email": "bob@gmail.com"},
    )
    assert too_soon.status_code == 429
    assert too_soon.json()["error_code"] == "otp_cooldown"

    # After cooldown elapses, resend issues a new valid OTP
    otp_repo.otps[0].created_at = datetime.now(timezone.utc) - timedelta(seconds=61)
    resend_resp = client.post(
        "/api/v1/auth/resend-otp",
        json={"email": "bob@gmail.com"},
    )
    assert resend_resp.status_code == 200
    new_otp = sent_emails[1][1]

    ok_verify = client.post(
        "/api/v1/auth/verify-otp",
        json={"email": "bob@gmail.com", "otp": new_otp},
    )
    assert ok_verify.status_code == 200


def test_forgot_password_returns_404_for_unknown_email_and_works_for_google_users(otp_test_env):
    client, user_repo, _, sent_emails = otp_test_env

    # 1. Unknown email returns 404 with clear message and sends no email
    unknown_resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "nobody@gmail.com"},
    )
    assert unknown_resp.status_code == 404
    assert unknown_resp.json()["error_code"] == "account_not_found"
    assert "create a new account" in unknown_resp.json()["detail"].lower()
    assert len(sent_emails) == 0

    # 2. Google-only user (hashed_password=None) sets a password via forgot-password
    import asyncio
    from tests.test_google_oauth import FakeAsyncSession

    google_user = asyncio.run(
        AuthService(FakeAsyncSession()).authenticate_with_google(
            google_id="google-emma",
            email="emma@gmail.com",
        )
    )
    assert google_user.hashed_password is None

    forgot_resp = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "emma@gmail.com"},
    )
    assert forgot_resp.status_code == 200
    assert len(sent_emails) == 1
    reset_otp = sent_emails[0][1]

    # Wrong code fails cleanly
    bad_reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "emma@gmail.com",
            "otp": "000000" if reset_otp != "000000" else "999999",
            "new_password": "NewPassword123",
        },
    )
    assert bad_reset.status_code == 400

    # Correct code sets the new password
    ok_reset = client.post(
        "/api/v1/auth/reset-password",
        json={
            "email": "emma@gmail.com",
            "otp": reset_otp,
            "new_password": "NewPassword123",
        },
    )
    assert ok_reset.status_code == 200
    assert user_repo.users[0].hashed_password is not None

    # User can now sign in with email + password
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "emma@gmail.com", "password": "NewPassword123"},
    )
    assert login_resp.status_code == 200
