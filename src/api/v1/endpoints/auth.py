from typing import Literal

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import JSONResponse, RedirectResponse
from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.exceptions import (
    BadRequestError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from src.core.oauth import (
    build_frontend_callback_url,
    build_google_authorize_url,
    create_oauth_state,
    exchange_code_for_google_tokens,
    verify_google_id_token,
    verify_oauth_state,
)
from src.db.models import User
from src.db.session import get_db_session
from src.dependencies.auth import get_current_user
from src.schemas.user import (
    ForgotPasswordRequest,
    GoogleTokenLoginRequest,
    RegisterResponse,
    ResendOtpRequest,
    ResetPasswordRequest,
    TokenResponse,
    UserLogin,
    UserRegister,
    UserResponse,
    VerifyOtpRequest,
)
from src.services.auth_service import AuthService

auth_router = APIRouter(prefix="/auth", tags=["Authentication"])


def _set_access_cookie(response: Response, access_token: str) -> None:
    response.set_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        value=access_token,
        max_age=settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.effective_cookie_samesite,
        path="/",
    )


def _clear_access_cookie(response: Response) -> None:
    response.delete_cookie(
        key=settings.ACCESS_COOKIE_NAME,
        httponly=True,
        secure=settings.COOKIE_SECURE,
        samesite=settings.effective_cookie_samesite,
        path="/",
    )


@auth_router.post(
    "/register",
    response_model=RegisterResponse,
    status_code=status.HTTP_201_CREATED,
)
async def register(
    user_data: UserRegister,
    db: AsyncSession = Depends(get_db_session),
):
    auth_service = AuthService(db)
    return await auth_service.register_user(user_data)


@auth_router.post("/verify-otp", response_model=TokenResponse)
async def verify_otp(
    payload: VerifyOtpRequest,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    """Verify the 6-digit registration code and log the user in with an HttpOnly cookie."""
    auth_service = AuthService(db)
    user = await auth_service.verify_registration_otp(payload.email, payload.otp)
    token_response = AuthService.issue_token_for_user(user.id)
    _set_access_cookie(response, token_response["access_token"])
    return token_response


@auth_router.post("/resend-otp")
async def resend_otp(
    payload: ResendOtpRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Resend a fresh 6-digit verification code after the cooldown period."""
    auth_service = AuthService(db)
    return await auth_service.resend_registration_otp(payload.email)


@auth_router.post("/forgot-password")
async def forgot_password(
    payload: ForgotPasswordRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Send a 6-digit password reset code to the user's email."""
    auth_service = AuthService(db)
    return await auth_service.request_password_reset(payload.email)


@auth_router.post("/reset-password")
async def reset_password(
    payload: ResetPasswordRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Verify the reset code and update the user's password."""
    auth_service = AuthService(db)
    return await auth_service.reset_password_with_otp(
        payload.email,
        payload.otp,
        payload.new_password,
    )


@auth_router.post("/login", response_model=TokenResponse)
async def login(
    login_data: UserLogin,
    response: Response,
    db: AsyncSession = Depends(get_db_session),
):
    auth_service = AuthService(db)
    token_response = await auth_service.login_user(login_data)
    _set_access_cookie(response, token_response["access_token"])
    return token_response


@auth_router.post("/logout")
async def logout(response: Response):
    """Clear the HttpOnly auth cookie."""
    _clear_access_cookie(response)
    return {"message": "Logged out successfully"}


@auth_router.get("/google/login")
async def google_login(
    mode: Literal["redirect", "json"] = Query(
        default="redirect",
        description=(
            "'redirect' sets an HttpOnly auth cookie and redirects back to FRONTEND_URL; "
            "'json' returns the SpendWise JWT directly in /callback for browser testing."
        ),
    ),
):
    """Step 1: Send the user's browser to Google's login page."""
    state = create_oauth_state(mode=mode)
    authorize_url = build_google_authorize_url(state)
    return RedirectResponse(url=authorize_url, status_code=status.HTTP_302_FOUND)


@auth_router.get("/google/callback")
async def google_callback(
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
    db: AsyncSession = Depends(get_db_session),
):
    """Step 2: Exchange Google code, set HttpOnly auth cookie, and redirect cleanly."""
    if not state:
        raise BadRequestError(
            "Missing OAuth state parameter",
            error_code="missing_oauth_state",
        )

    try:
        state_payload = verify_oauth_state(state)
    except ValueError as exc:
        raise BadRequestError(str(exc), error_code="invalid_oauth_state") from exc

    mode = state_payload.get("mode", "redirect")

    if error:
        logger.warning(f"Google OAuth returned error: {error}")
        if mode == "redirect":
            return RedirectResponse(
                url=build_frontend_callback_url(error=error),
                status_code=status.HTTP_302_FOUND,
            )
        raise BadRequestError(f"Google OAuth error: {error}", error_code="oauth_error")

    if not code:
        if mode == "redirect":
            return RedirectResponse(
                url=build_frontend_callback_url(error="missing_code"),
                status_code=status.HTTP_302_FOUND,
            )
        raise BadRequestError(
            "Missing authorization code",
            error_code="missing_oauth_code",
        )

    try:
        token_data = await exchange_code_for_google_tokens(code)
        google_user = await verify_google_id_token(token_data["id_token"])
        user = await AuthService(db).authenticate_with_google(
            google_id=google_user.google_id,
            email=google_user.email,
        )
    except ServiceUnavailableError:
        raise
    except ValueError as exc:
        logger.warning(f"Google OAuth callback failed: {exc}")
        if mode == "redirect":
            return RedirectResponse(
                url=build_frontend_callback_url(error="oauth_failed"),
                status_code=status.HTTP_302_FOUND,
            )
        raise UnauthorizedError(str(exc), error_code="oauth_failed") from exc

    token_response = AuthService.issue_token_for_user(user.id)

    if mode == "json":
        json_response = JSONResponse(content=token_response)
        _set_access_cookie(json_response, token_response["access_token"])
        return json_response

    redirect_response = RedirectResponse(
        url=build_frontend_callback_url(),
        status_code=status.HTTP_302_FOUND,
    )
    _set_access_cookie(redirect_response, token_response["access_token"])
    return redirect_response


@auth_router.get("/me", response_model=UserResponse)
async def get_profile(
    current_user: User = Depends(get_current_user),
):
    return current_user


@auth_router.post("/google/token", response_model=TokenResponse)
async def google_token_login(
    payload: GoogleTokenLoginRequest,
    db: AsyncSession = Depends(get_db_session),
):
    """Verify a Google ID token from mobile and issue a SpendWise JWT."""
    try:
        google_user = await verify_google_id_token(payload.id_token)
        user = await AuthService(db).authenticate_with_google(
            google_id=google_user.google_id,
            email=google_user.email,
        )
    except ServiceUnavailableError:
        raise
    except ValueError as exc:
        raise UnauthorizedError(str(exc), error_code="oauth_failed") from exc

    return AuthService.issue_token_for_user(user.id)