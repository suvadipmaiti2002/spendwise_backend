import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.exceptions import UnauthorizedError
from src.core.security import decode_access_token
from src.db import get_db_session
from src.db.models import User
from src.services.auth_service import AuthService

bearer_scheme = HTTPBearer(auto_error=False)


async def get_current_user(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: AsyncSession = Depends(get_db_session),
) -> User:
    token = (
        credentials.credentials
        if credentials is not None
        else request.cookies.get(settings.ACCESS_COOKIE_NAME)
    )

    if not token:
        raise UnauthorizedError(
            "Authentication required",
            error_code="authentication_required",
        )

    try:
        user_id = decode_access_token(token)
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise UnauthorizedError(
            "Invalid or expired token",
            error_code="invalid_token",
        ) from exc

    user = await AuthService(db).get_user_by_id(user_id)

    if user is None:
        raise UnauthorizedError(
            "User not found",
            error_code="user_not_found",
        )

    return user
