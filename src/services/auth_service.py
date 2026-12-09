import math
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import status
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.config import settings
from src.core.email import (
    send_password_reset_otp_email,
    send_verification_otp_email,
)
from src.core.exceptions import (
    AppError,
    BadRequestError,
    ConflictError,
    ForbiddenError,
    NotFoundError,
    UnauthorizedError,
)
from src.core.security import (
    create_access_token,
    generate_otp_code,
    hash_otp,
    hash_password,
    verify_otp_hash,
    verify_password,
)
from src.db.models import EmailOtp, User
from src.repositories.email_otp_repository import EmailOtpRepository
from src.repositories.user_repository import UserRepository
from src.schemas.user import UserLogin, UserRegister

EMAIL_VERIFY_PURPOSE = "email_verify"
PASSWORD_RESET_PURPOSE = "password_reset"


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repository = UserRepository(db)
        self.email_otp_repository = EmailOtpRepository(db)

    @staticmethod
    def _normalize_email(email: str) -> str:
        return email.strip().lower()

    @staticmethod
    def issue_token_for_user(user_id: UUID) -> dict[str, str]:
        return {
            "access_token": create_access_token(user_id),
            "token_type": "bearer",
        }

    async def _create_and_send_otp(
        self,
        user: User,
        purpose: str = EMAIL_VERIFY_PURPOSE,
    ) -> None:
        now = datetime.now(timezone.utc)
        latest_otp = await self.email_otp_repository.get_latest(user.id, purpose)
        if latest_otp is not None:
            created_at = latest_otp.created_at
            if created_at.tzinfo is None:
                created_at = created_at.replace(tzinfo=timezone.utc)
            elapsed = (now - created_at).total_seconds()
            if elapsed < settings.OTP_RESEND_COOLDOWN_SECONDS:
                wait_seconds = max(
                    1,
                    math.ceil(settings.OTP_RESEND_COOLDOWN_SECONDS - elapsed),
                )
                raise AppError(
                    f"Please wait {wait_seconds} seconds before requesting a new verification code.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    error_code="otp_cooldown",
                )

        await self.email_otp_repository.invalidate_active(user.id, purpose)

        otp_code = generate_otp_code()
        expires_at = now + timedelta(minutes=settings.OTP_EXPIRE_MINUTES)
        await self.email_otp_repository.create({
            "user_id": user.id,
            "purpose": purpose,
            "otp_hash": hash_otp(user.id, purpose, otp_code),
            "expires_at": expires_at,
            "attempts": 0,
        })

        if purpose == PASSWORD_RESET_PURPOSE:
            await send_password_reset_otp_email(user.email, otp_code)
        else:
            await send_verification_otp_email(user.email, otp_code)

    async def _verify_active_otp(
        self,
        user: User,
        purpose: str,
        otp: str,
    ) -> EmailOtp:
        """Validate an active OTP for expiry and max-attempt limits."""
        record = await self.email_otp_repository.get_latest_active(user.id, purpose)
        if record is None:
            raise BadRequestError(
                "Your verification code has expired or is no longer valid. Please click 'Resend code' to get a new one.",
                error_code="invalid_otp",
            )

        now = datetime.now(timezone.utc)
        expires_at = record.expires_at
        if expires_at.tzinfo is None:
            expires_at = expires_at.replace(tzinfo=timezone.utc)

        if expires_at <= now:
            await self.email_otp_repository.update(record.id, {"consumed_at": now})
            await self.db.commit()
            raise BadRequestError(
                "Your verification code has expired. Please click 'Resend code' to get a new one.",
                error_code="otp_expired",
            )

        if not verify_otp_hash(user.id, purpose, otp, record.otp_hash):
            new_attempts = record.attempts + 1
            if new_attempts >= settings.OTP_MAX_ATTEMPTS:
                await self.email_otp_repository.update(
                    record.id,
                    {"attempts": new_attempts, "consumed_at": now},
                )
                await self.db.commit()
                raise BadRequestError(
                    "That code is no longer valid after multiple wrong tries. Please click 'Resend code' to get a new one.",
                    error_code="otp_max_attempts_exceeded",
                )

            await self.email_otp_repository.update(
                record.id,
                {"attempts": new_attempts},
            )
            await self.db.commit()
            raise BadRequestError(
                "Incorrect verification code. Please check your email and try again.",
                error_code="invalid_otp",
            )

        return record

    async def register_user(self, user_data: UserRegister) -> dict:
        normalized_email = self._normalize_email(user_data.email)
        existing_user = await self.user_repository.get_by_email(normalized_email)

        if existing_user and existing_user.is_email_verified:
            raise ConflictError(
                "Email already registered",
                error_code="email_already_registered",
            )

        try:
            hashed_password = hash_password(user_data.password)

            if existing_user is not None:
                user = await self.user_repository.update(
                    existing_user.id,
                    {
                        "hashed_password": hashed_password,
                        "auth_provider": "local",
                    },
                )
            else:
                user = await self.user_repository.create({
                    "email": normalized_email,
                    "hashed_password": hashed_password,
                    "auth_provider": "local",
                    "is_email_verified": False,
                })

            await self._create_and_send_otp(user, EMAIL_VERIFY_PURPOSE)  # type: ignore[arg-type]
            await self.db.commit()
            return {
                "message": "We sent a 6-digit verification code to your email.",
                "email": user.email,  # type: ignore[union-attr]
                "verification_required": True,
            }

        except Exception:
            await self.db.rollback()
            raise

    async def verify_registration_otp(self, email: str, otp: str) -> User:
        normalized_email = self._normalize_email(email)
        user = await self.user_repository.get_by_email(normalized_email)

        if user is None:
            raise BadRequestError(
                "That verification code is incorrect or expired. Please check it or request a new code.",
                error_code="invalid_otp",
            )

        if user.is_email_verified:
            raise ConflictError(
                "Your email is already verified. Please sign in.",
                error_code="email_already_verified",
            )

        record = await self._verify_active_otp(user, EMAIL_VERIFY_PURPOSE, otp)
        now = datetime.now(timezone.utc)

        try:
            await self.email_otp_repository.update(record.id, {"consumed_at": now})
            updated_user = await self.user_repository.update(
                user.id,
                {"is_email_verified": True},
            )
            await self.db.commit()
            return updated_user  # type: ignore[return-value]
        except Exception:
            await self.db.rollback()
            raise

    async def resend_registration_otp(self, email: str) -> dict[str, str]:
        normalized_email = self._normalize_email(email)
        user = await self.user_repository.get_by_email(normalized_email)

        if user is None:
            raise NotFoundError(
                "No account exists with this email. Please create a new account.",
                error_code="account_not_found",
            )

        if user.is_email_verified:
            raise ConflictError(
                "Your email is already verified. Please sign in.",
                error_code="email_already_verified",
            )

        try:
            await self._create_and_send_otp(user, EMAIL_VERIFY_PURPOSE)
            await self.db.commit()
            return {"message": "We sent a new 6-digit verification code to your email."}
        except Exception:
            await self.db.rollback()
            raise

    async def request_password_reset(self, email: str) -> dict[str, str]:
        """Send a 6-digit password reset code, or return 404 if the email has no account."""
        normalized_email = self._normalize_email(email)
        user = await self.user_repository.get_by_email(normalized_email)

        if user is None:
            raise NotFoundError(
                "No account exists with this email. Please create a new account.",
                error_code="account_not_found",
            )

        try:
            await self._create_and_send_otp(user, PASSWORD_RESET_PURPOSE)
            await self.db.commit()
            return {
                "message": "We sent a 6-digit password reset code to your email."
            }
        except Exception:
            await self.db.rollback()
            raise

    async def reset_password_with_otp(
        self,
        email: str,
        otp: str,
        new_password: str,
    ) -> dict[str, str]:
        """Verify reset OTP and set/update password (also works for Google-only users)."""
        normalized_email = self._normalize_email(email)
        user = await self.user_repository.get_by_email(normalized_email)

        if user is None:
            raise BadRequestError(
                "That verification code is incorrect or expired. Please check it or request a new code.",
                error_code="invalid_otp",
            )

        record = await self._verify_active_otp(user, PASSWORD_RESET_PURPOSE, otp)
        now = datetime.now(timezone.utc)

        try:
            await self.email_otp_repository.update(record.id, {"consumed_at": now})
            await self.user_repository.update(
                user.id,
                {
                    "hashed_password": hash_password(new_password),
                    "is_email_verified": True,
                },
            )
            await self.db.commit()
            return {
                "message": "Your password has been updated. You can now sign in."
            }
        except Exception:
            await self.db.rollback()
            raise

    async def login_user(self, login_data: UserLogin) -> dict[str, str]:
        normalized_email = self._normalize_email(login_data.email)
        user = await self.user_repository.get_by_email(normalized_email)

        if not user or not user.hashed_password:
            raise UnauthorizedError(
                "Invalid email or password",
                error_code="invalid_credentials",
            )

        if not verify_password(login_data.password, user.hashed_password):
            raise UnauthorizedError(
                "Invalid email or password",
                error_code="invalid_credentials",
            )

        if not user.is_email_verified:
            raise ForbiddenError(
                "Please verify your email before signing in. Check your inbox for the 6-digit code or request a new one.",
                error_code="email_not_verified",
            )

        return self.issue_token_for_user(user.id)

    async def authenticate_with_google(
        self,
        google_id: str,
        email: str,
    ) -> User:
        """Find or create a user from verified Google OAuth claims."""
        normalized_email = self._normalize_email(email)

        try:
            user = await self.user_repository.get_by_google_id(google_id)
            if user:
                return user

            existing_user = await self.user_repository.get_by_email(normalized_email)
            if existing_user:
                if existing_user.is_email_verified:
                    linked_user = await self.user_repository.update(
                        existing_user.id,
                        {"google_id": google_id},
                    )
                    await self.db.commit()
                    return linked_user  # type: ignore[return-value]

                await self.email_otp_repository.invalidate_active(
                    existing_user.id,
                    EMAIL_VERIFY_PURPOSE,
                )
                claimed_user = await self.user_repository.update(
                    existing_user.id,
                    {
                        "google_id": google_id,
                        "hashed_password": None,
                        "auth_provider": "google",
                        "is_email_verified": True,
                    },
                )
                await self.db.commit()
                return claimed_user  # type: ignore[return-value]

            new_user = await self.user_repository.create({
                "email": normalized_email,
                "google_id": google_id,
                "hashed_password": None,
                "auth_provider": "google",
                "is_email_verified": True,
            })
            await self.db.commit()
            return new_user

        except Exception:
            await self.db.rollback()
            raise

    async def get_user_by_id(self, user_id: UUID) -> User | None:
        return await self.user_repository.get_by_id(user_id)
