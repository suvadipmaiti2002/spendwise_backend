import uuid
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.core.config import settings
from src.core.oauth import create_oauth_state
from src.core.security import create_access_token, decode_access_token, hash_password
from src.db.models import User
from src.db.session import get_db_session
from src.services.auth_service import AuthService
from tests.test_google_oauth import (
    FakeAsyncSession,
    InMemoryEmailOtpRepo,
    InMemoryUserRepo,
)


@pytest.fixture
def auth_test_env(monkeypatch):
    session = FakeAsyncSession()
    user_repo = InMemoryUserRepo()
    otp_repo = InMemoryEmailOtpRepo()

    now = datetime.now(timezone.utc)
    user = User(
        id=uuid.uuid4(),
        email="alice@gmail.com",
        hashed_password=hash_password("StrongPass123"),
        google_id=None,
        auth_provider="local",
        is_email_verified=True,
        created_at=now,
        updated_at=now,
    )
    user_repo.users.append(user)

    async def _override_get_db():
        yield session

    def _service_init(self, db):
        self.db = db
        self.user_repository = user_repo
        self.email_otp_repository = otp_repo

    monkeypatch.setattr(AuthService, "__init__", _service_init)
    app.dependency_overrides[get_db_session] = _override_get_db
    try:
        yield user
    finally:
        app.dependency_overrides.clear()


def test_access_token_rejects_oauth_state_jwt():
    state_jwt = create_oauth_state(mode="redirect")
    with pytest.raises(ValueError, match="Invalid token"):
        decode_access_token(state_jwt)

    user_id = uuid.uuid4()
    access_jwt = create_access_token(user_id)
    assert decode_access_token(access_jwt) == user_id


def test_cookie_and_bearer_auth_and_logout(auth_test_env):
    user = auth_test_env
    client = TestClient(app)

    # 1. Login sets HttpOnly cookie and also returns Bearer token
    login_resp = client.post(
        "/api/v1/auth/login",
        json={"email": "alice@gmail.com", "password": "StrongPass123"},
    )
    assert login_resp.status_code == 200
    token = login_resp.json()["access_token"]
    assert decode_access_token(token) == user.id
    assert settings.ACCESS_COOKIE_NAME in login_resp.cookies

    # 2. Protected route works via HttpOnly cookie automatically
    me_cookie_resp = client.get("/api/v1/auth/me")
    assert me_cookie_resp.status_code == 200
    assert me_cookie_resp.json()["email"] == "alice@gmail.com"

    # 3. Protected route also works via Authorization: Bearer header (e.g. Swagger)
    bearer_client = TestClient(app)
    me_bearer_resp = bearer_client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert me_bearer_resp.status_code == 200
    assert me_bearer_resp.json()["email"] == "alice@gmail.com"

    # 4. Logout clears the HttpOnly cookie so /auth/me returns 401
    logout_resp = client.post("/api/v1/auth/logout")
    assert logout_resp.status_code == 200
    assert client.get("/api/v1/auth/me").status_code == 401
