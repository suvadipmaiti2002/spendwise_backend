import hashlib
import hmac
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import jwt
from pwdlib import PasswordHash

from src.core.config import settings

password_hasher = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plain-text password using Argon2id."""
    return password_hasher.hash(password)


def verify_password(password: str, hashed_password: str) -> bool:
    """Verify a plain-text password against its stored hash."""
    return password_hasher.verify(password, hashed_password)


def generate_otp_code() -> str:
    """Generate a cryptographically random 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def hash_otp(user_id: UUID, purpose: str, otp: str) -> str:
    """Create a keyed HMAC-SHA256 digest of an OTP scoped to user and purpose."""
    message = f"{user_id}:{purpose}:{otp}".encode("utf-8")
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"),
        message,
        hashlib.sha256,
    ).hexdigest()


def verify_otp_hash(
    user_id: UUID,
    purpose: str,
    otp: str,
    expected_hash: str,
) -> bool:
    """Constant-time comparison of an OTP against its stored hash."""
    candidate_hash = hash_otp(user_id, purpose, otp)
    return hmac.compare_digest(candidate_hash, expected_hash)


def create_access_token(user_id: UUID) -> str:
    """Issue a signed JWT access token with standard claims."""
    now = datetime.now(timezone.utc)
    expiration = now + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "type": "access",
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "iat": now,
        "exp": expiration,
        "jti": str(uuid4()),
    }
    return jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)


def decode_access_token(token: str) -> UUID:
    """Validate signature, expiry, issuer, audience, and token type."""
    try:
        payload = jwt.decode(
            token,
            settings.SECRET_KEY,
            algorithms=[settings.ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
        )
        if payload.get("type") != "access":
            raise ValueError("Invalid token type")
        user_id = payload.get("sub")
        if user_id is None:
            raise ValueError("Invalid token: missing subject")
        return UUID(user_id)
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, ValueError) as e:
        raise ValueError(f"Invalid token: {str(e)}")
