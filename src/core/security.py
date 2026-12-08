from pwdlib import PasswordHash
from uuid import UUID
import jwt
from src.core.config import settings
from datetime import datetime, timedelta, timezone

password_hasher = PasswordHash.recommended()

def hash_password(password: str) -> str:
    """
    Hashes a password using the PasswordHash library.

    Args:
        password (str): The plain text password to be hashed.

    Returns:
        str: The hashed password.
    """
    return password_hasher.hash(password)

def verify_password(password: str, hashed_password: str) -> bool:
    """
    Verifies a password against its hashed version.

    Args:
        password (str): The plain text password to be verified.
        hashed_password (str): The hashed password to compare against.

    Returns:
        bool: True if the password matches the hashed version, False otherwise.
    """
    return password_hasher.verify(password, hashed_password)


def create_access_token(user_id: UUID)-> str:
    expiration = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload = {
        "sub": str(user_id),
        "exp": expiration
    }
    token = jwt.encode(payload, settings.SECRET_KEY, algorithm=settings.ALGORITHM)
    return token

def decode_access_token(token: str)-> UUID:
    try:
        payload = jwt.decode(token, settings.SECRET_KEY, algorithms=[settings.ALGORITHM])
        user_id = payload.get("sub")
        if user_id is None:
            raise ValueError("Invalid token: missing subject")
        return UUID(user_id)
    except (jwt.ExpiredSignatureError, jwt.InvalidTokenError, ValueError) as e:
        raise ValueError(f"Invalid token: {str(e)}")