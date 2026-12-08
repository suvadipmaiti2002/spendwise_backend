
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.session import get_db_session
from src.db.models import User
from src.schemas.user import UserRegister, UserLogin, UserResponse
from src.services.auth_service import AuthService
from src.dependencies.auth import get_current_user
from loguru import logger

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


@auth_router.post(
    "/register",
    response_model=UserResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    user_data: UserRegister,
    db: AsyncSession = Depends(get_db_session),
):
    auth_service = AuthService(db)

    try:
        user = await auth_service.register_user(user_data)
        return user

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        )


@auth_router.post("/login")
async def login(
    login_data: UserLogin,
    db: AsyncSession = Depends(get_db_session),
):
    auth_service = AuthService(db)

    try:
        return await auth_service.login_user(login_data)

    except ValueError as exc:
        logger.warning(f"Login failed: {exc}")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        )


@auth_router.get("/me", response_model=UserResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user
