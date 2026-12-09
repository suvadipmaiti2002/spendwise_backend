import asyncio
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Literal
from urllib.parse import urlencode

import httpx
import jwt
from google.auth.transport import requests as google_requests
from google.oauth2 import id_token as google_id_token

from src.core.config import settings
from src.core.exceptions import ServiceUnavailableError

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_VALID_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}

STATE_EXPIRE_MINUTES = 10


@dataclass(frozen=True)
class GoogleUserInfo:
    google_id: str
    email: str


def ensure_google_oauth_configured() -> None:
    if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
        raise ServiceUnavailableError(
            "Google OAuth is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in .env.",
            error_code="oauth_not_configured",
        )


def create_oauth_state(mode: Literal["redirect", "json"] = "redirect") -> str:
    """Create a short-lived signed state string so /callback knows this login came from us."""
    payload = {
        "purpose": "google_oauth_state",
        "nonce": secrets.token_urlsafe(16),
        "mode": mode,
        "exp": datetime.now(timezone.utc) + timedelta(minutes=STATE_EXPIRE_MINUTES),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def verify_oauth_state(state: str) -> dict:
    """Check that the state returned by Google was signed by our server and hasn't expired."""
    try:
        payload = jwt.decode(
            state,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
        )
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError) as exc:
        raise ValueError("Invalid or expired OAuth state") from exc

    if payload.get("purpose") != "google_oauth_state":
        raise ValueError("Invalid OAuth state")

    return payload


def build_google_authorize_url(state: str) -> str:
    """Build the Google login URL where the browser is redirected."""
    ensure_google_oauth_configured()
    params = {
        "client_id": settings.GOOGLE_CLIENT_ID,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "access_type": "online",
        "prompt": "select_account",
    }
    return f"{GOOGLE_AUTH_URL}?{urlencode(params)}"


async def exchange_code_for_google_tokens(code: str) -> dict:
    """Trade Google's temporary ?code=... for Google's tokens (server-to-server)."""
    ensure_google_oauth_configured()
    data = {
        "code": code,
        "client_id": settings.GOOGLE_CLIENT_ID,
        "client_secret": settings.GOOGLE_CLIENT_SECRET,
        "redirect_uri": settings.GOOGLE_REDIRECT_URI,
        "grant_type": "authorization_code",
    }

    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(GOOGLE_TOKEN_URL, data=data)

    if response.status_code != 200:
        raise ValueError("Failed to exchange authorization code with Google")

    token_payload = response.json()
    if "id_token" not in token_payload:
        raise ValueError("Google token response did not include an id_token")

    return token_payload


async def verify_google_id_token(raw_id_token: str) -> GoogleUserInfo:
    """Verify Google's ID token and extract the user's Google ID and verified email."""
    ensure_google_oauth_configured()

    def _verify() -> dict:
        return google_id_token.verify_oauth2_token(
            raw_id_token,
            google_requests.Request(),
            settings.GOOGLE_CLIENT_ID,
        )

    try:
        claims = await asyncio.to_thread(_verify)
    except ValueError as exc:
        raise ValueError("Invalid Google ID token") from exc

    if claims.get("iss") not in GOOGLE_VALID_ISSUERS:
        raise ValueError("Invalid Google ID token issuer")

    if not claims.get("email_verified"):
        raise ValueError("Google email address is not verified")

    google_id = claims.get("sub")
    email = claims.get("email")
    if not google_id or not email:
        raise ValueError("Google ID token missing required user claims")

    return GoogleUserInfo(
        google_id=str(google_id),
        email=str(email).strip().lower(),
    )


def build_frontend_callback_url(
    *,
    error: str | None = None,
) -> str:
    """Build the frontend URL to redirect back to after setting the HttpOnly cookie."""
    base = settings.FRONTEND_URL.rstrip("/")
    path = "/" + settings.FRONTEND_OAUTH_CALLBACK_PATH.lstrip("/")
    if error is not None:
        return f"{base}{path}?{urlencode({'error': error})}"
    return f"{base}{path}"
