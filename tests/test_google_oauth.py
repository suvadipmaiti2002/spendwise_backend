import uuid
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi.testclient import TestClient

from src.app import app
from src.core import oauth
from src.core.config import settings
from src.core.security import decode_access_token, hash_password
from src.db.models import EmailOtp, User
from src.db.session import get_db_session
from src.schemas.user import UserLogin
from src.services.auth_service import AuthService


class FakeAsyncSession:
    """Minimal async DB session double for unit/endpoint tests."""

    def __init__(self):
        self.committed = False
        self.rolled_back = False

    async def commit(self):
        self.committed = True

    async def rollback(self):
        self.rolled_back = True


class InMemoryUserRepo:
    def __init__(self, users: list[User] | None = None):
        self.users: list[User] = users or []

    async def get_by_email(self, email: str) -> User | None:
        return next((u for u in self.users if u.email == email), None)

    async def get_by_google_id(self, google_id: str) -> User | None:
        return next((u for u in self.users if u.google_id == google_id), None)

    async def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return next((u for u in self.users if u.id == user_id), None)

    async def create(self, data: dict) -> User:
        now = datetime.now(timezone.utc)
        user = User(
            id=uuid.uuid4(),
            email=data["email"],
            hashed_password=data.get("hashed_password"),
            google_id=data.get("google_id"),
            auth_provider=data.get("auth_provider", "local"),
            is_email_verified=data.get("is_email_verified", False),
            created_at=now,
            updated_at=now,
        )
        self.users.append(user)
        return user

    async def update(self, user_id: uuid.UUID, data: dict) -> User | None:
        user = await self.get_by_id(user_id)
        if not user:
            return None
        for key, value in data.items():
            setattr(user, key, value)
        return user


class InMemoryEmailOtpRepo:
    def __init__(self):
        self.otps: list[EmailOtp] = []

    async def create(self, data: dict) -> EmailOtp:
        record = EmailOtp(
            id=uuid.uuid4(),
            user_id=data["user_id"],
            purpose=data["purpose"],
            otp_hash=data["otp_hash"],
            expires_at=data["expires_at"],
            attempts=data.get("attempts", 0),
            consumed_at=None,
            created_at=datetime.now(timezone.utc),
        )
        self.otps.append(record)
        return record

    async def update(self, otp_id: uuid.UUID, data: dict) -> EmailOtp | None:
        record = next((o for o in self.otps if o.id == otp_id), None)
        if not record:
            return None
        for key, value in data.items():
            setattr(record, key, value)
        return record

    async def get_latest_active(
        self,
        user_id: uuid.UUID,
        purpose: str,
    ) -> EmailOtp | None:
        matches = [
            o
            for o in self.otps
            if o.user_id == user_id and o.purpose == purpose and o.consumed_at is None
        ]
        return matches[-1] if matches else None

    async def get_latest(
        self,
        user_id: uuid.UUID,
        purpose: str,
    ) -> EmailOtp | None:
        matches = [
            o for o in self.otps if o.user_id == user_id and o.purpose == purpose
        ]
        return matches[-1] if matches else None

    async def invalidate_active(self, user_id: uuid.UUID, purpose: str) -> None:
        now = datetime.now(timezone.utc)
        for o in self.otps:
            if o.user_id == user_id and o.purpose == purpose and o.consumed_at is None:
                o.consumed_at = now


@pytest.fixture
def configured_google(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(
        settings,
        "GOOGLE_REDIRECT_URI",
        "http://localhost:8000/api/v1/auth/google/callback",
    )
    monkeypatch.setattr(settings, "FRONTEND_URL", "http://localhost:5173")
    monkeypatch.setattr(settings, "FRONTEND_OAUTH_CALLBACK_PATH", "/auth/callback")


@pytest.fixture
def fake_db(monkeypatch):
    session = FakeAsyncSession()
    user_repo = InMemoryUserRepo()
    otp_repo = InMemoryEmailOtpRepo()

    async def _override_get_db():
        yield session

    def _service_init(self, db):
        self.db = db
        self.user_repository = user_repo
        self.email_otp_repository = otp_repo

    monkeypatch.setattr(AuthService, "__init__", _service_init)
    app.dependency_overrides[get_db_session] = _override_get_db
    try:
        yield session, user_repo
    finally:
        app.dependency_overrides.clear()


def test_google_login_requires_configuration(monkeypatch):
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", None)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", None)
    client = TestClient(app)

    response = client.get("/api/v1/auth/google/login", follow_redirects=False)

    assert response.status_code == 503


def test_google_login_redirects_with_signed_state(configured_google):
    client = TestClient(app)

    response = client.get(
        "/api/v1/auth/google/login?mode=redirect",
        follow_redirects=False,
    )

    assert response.status_code == 302
    location = response.headers["location"]
    parsed = urlparse(location)
    assert parsed.netloc == "accounts.google.com"
    params = parse_qs(parsed.query)
    assert params["client_id"] == ["test-client-id"]
    assert params["redirect_uri"] == ["http://localhost:8000/api/v1/auth/google/callback"]
    assert params["response_type"] == ["code"]
    assert "openid" in params["scope"][0]

    state_payload = oauth.verify_oauth_state(params["state"][0])
    assert state_payload["mode"] == "redirect"


def test_google_callback_rejects_invalid_state(configured_google, fake_db):
    client = TestClient(app)

    response = client.get(
        "/api/v1/auth/google/callback?code=abc&state=tampered",
        follow_redirects=False,
    )

    assert response.status_code == 400


def test_google_callback_json_mode_creates_user_and_sets_auth_cookie(
    configured_google,
    fake_db,
    monkeypatch,
):
    session, user_repo = fake_db

    async def _fake_exchange(code: str):
        assert code == "google-auth-code"
        return {"id_token": "fake-id-token"}

    async def _fake_verify(raw_token: str):
        assert raw_token == "fake-id-token"
        return oauth.GoogleUserInfo(
            google_id="google-sub-123",
            email="alice@gmail.com",
        )

    monkeypatch.setattr(
        "src.api.v1.endpoints.auth.exchange_code_for_google_tokens",
        _fake_exchange,
    )
    monkeypatch.setattr(
        "src.api.v1.endpoints.auth.verify_google_id_token",
        _fake_verify,
    )

    state = oauth.create_oauth_state(mode="json")
    client = TestClient(app)

    response = client.get(
        f"/api/v1/auth/google/callback?code=google-auth-code&state={state}",
        follow_redirects=False,
    )

    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert session.committed is True
    assert len(user_repo.users) == 1
    assert settings.ACCESS_COOKIE_NAME in response.cookies

    created_user = user_repo.users[0]
    assert created_user.email == "alice@gmail.com"
    assert created_user.google_id == "google-sub-123"
    assert created_user.hashed_password is None
    assert created_user.auth_provider == "google"
    assert created_user.is_email_verified is True
    assert decode_access_token(body["access_token"]) == created_user.id


def test_google_callback_redirect_mode_sets_cookie_and_authenticates_me(
    configured_google,
    fake_db,
    monkeypatch,
):
    _, user_repo = fake_db

    async def _fake_exchange(code: str):
        return {"id_token": "fake-id-token"}

    async def _fake_verify(raw_token: str):
        return oauth.GoogleUserInfo(
            google_id="google-sub-456",
            email="bob@gmail.com",
        )

    monkeypatch.setattr(
        "src.api.v1.endpoints.auth.exchange_code_for_google_tokens",
        _fake_exchange,
    )
    monkeypatch.setattr(
        "src.api.v1.endpoints.auth.verify_google_id_token",
        _fake_verify,
    )

    state = oauth.create_oauth_state(mode="redirect")
    client = TestClient(app)

    callback_resp = client.get(
        f"/api/v1/auth/google/callback?code=auth-code&state={state}",
        follow_redirects=False,
    )

    assert callback_resp.status_code == 302
    redirect_url = urlparse(callback_resp.headers["location"])
    assert f"{redirect_url.scheme}://{redirect_url.netloc}{redirect_url.path}" == (
        "http://localhost:5173/auth/callback"
    )
    assert redirect_url.query == ""
    assert settings.ACCESS_COOKIE_NAME in callback_resp.cookies

    # Browser automatically sends the HttpOnly cookie to /auth/me
    me_resp = client.get("/api/v1/auth/me")
    assert me_resp.status_code == 200
    assert me_resp.json()["email"] == "bob@gmail.com"
    assert me_resp.json()["id"] == str(user_repo.users[0].id)


@pytest.mark.anyio
async def test_google_links_verified_local_user_and_claims_unverified_local_user(fake_db):
    _, user_repo = fake_db
    now = datetime.now(timezone.utc)
    verified_local = User(
        id=uuid.uuid4(),
        email="carol@gmail.com",
        hashed_password=hash_password("StrongPass123"),
        google_id=None,
        auth_provider="local",
        is_email_verified=True,
        created_at=now,
        updated_at=now,
    )
    unverified_squatter = User(
        id=uuid.uuid4(),
        email="victim@gmail.com",
        hashed_password=hash_password("AttackerPass123"),
        google_id=None,
        auth_provider="local",
        is_email_verified=False,
        created_at=now,
        updated_at=now,
    )
    user_repo.users.extend([verified_local, unverified_squatter])

    service = AuthService(FakeAsyncSession())
    linked = await service.authenticate_with_google(
        google_id="google-carol",
        email="Carol@Gmail.com",
    )
    assert linked.id == verified_local.id
    assert linked.google_id == "google-carol"
    assert linked.hashed_password is not None

    # Pre-hijacking protection: unverified local password is wiped when real Google owner signs in
    claimed = await service.authenticate_with_google(
        google_id="google-victim",
        email="victim@gmail.com",
    )
    assert claimed.id == unverified_squatter.id
    assert claimed.google_id == "google-victim"
    assert claimed.hashed_password is None
    assert claimed.auth_provider == "google"
    assert claimed.is_email_verified is True

    # Google-only user cannot log in via password
    with pytest.raises(ValueError, match="Invalid email or password"):
        await service.login_user(
            UserLogin(email="victim@gmail.com", password="AttackerPass123")
        )


@pytest.mark.anyio
async def test_verify_google_id_token_rejects_unverified_email(
    configured_google,
    monkeypatch,
):
    monkeypatch.setattr(
        oauth.google_id_token,
        "verify_oauth2_token",
        lambda *_args, **_kwargs: {
            "iss": "https://accounts.google.com",
            "sub": "google-unverified",
            "email": "unverified@gmail.com",
            "email_verified": False,
        },
    )

    with pytest.raises(ValueError, match="not verified"):
        await oauth.verify_google_id_token("raw-token")
