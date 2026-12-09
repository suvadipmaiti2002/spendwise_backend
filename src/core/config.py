from typing import Literal

from loguru import logger
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    DATABASE_URL: str
    DEBUG: bool = True

    SECRET_KEY: str
    ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 1440
    JWT_ISSUER: str = "spendwise-api"
    JWT_AUDIENCE: str = "spendwise-app"

    ACCESS_COOKIE_NAME: str = "spendwise_access_token"
    COOKIE_SECURE: bool = False
    COOKIE_SAMESITE: Literal["lax", "strict", "none"] = "lax"

    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173,http://localhost:3000"

    # Email & OTP configuration
    EMAIL_PROVIDER: Literal["console", "brevo", "resend"] = "console"
    EMAIL_FROM: str = "noreply@spendwise.local"
    EMAIL_FROM_NAME: str = "SpendWise"
    BREVO_API_KEY: str | None = None
    RESEND_API_KEY: str | None = None
    OTP_EXPIRE_MINUTES: int = 10
    OTP_MAX_ATTEMPTS: int = 5
    OTP_RESEND_COOLDOWN_SECONDS: int = 60

    GOOGLE_CLIENT_ID: str | None = None
    GOOGLE_CLIENT_SECRET: str | None = None
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/v1/auth/google/callback"
    FRONTEND_URL: str = "http://localhost:5173"
    FRONTEND_OAUTH_CALLBACK_PATH: str = "/auth/callback"

    @field_validator("DATABASE_URL")
    @classmethod
    def normalize_database_url(cls, value: str) -> str:
        url = value.strip()
        if url.startswith("postgres://"):
            url = "postgresql+asyncpg://" + url[len("postgres://"):]
        elif url.startswith("postgresql://"):
            url = "postgresql+asyncpg://" + url[len("postgresql://"):]

        # asyncpg expects `ssl=require` rather than libpq's `sslmode=require`
        if "sslmode=" in url and "ssl=" not in url:
            url = url.replace("sslmode=", "ssl=")

        return url

    @property
    def cors_origins_list(self) -> list[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]
        frontend_origin = self.FRONTEND_URL.strip().rstrip("/")
        if frontend_origin and frontend_origin not in origins:
            origins.append(frontend_origin)
        return origins

    @property
    def effective_cookie_samesite(self) -> Literal["lax", "strict", "none"]:
        # Browsers reject SameSite=None cookies unless Secure=True (HTTPS)
        if self.COOKIE_SAMESITE == "none" and not self.COOKIE_SECURE:
            logger.warning(
                "COOKIE_SAMESITE='none' requires COOKIE_SECURE=True; falling back to 'lax' for HTTP."
            )
            return "lax"
        return self.COOKIE_SAMESITE

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
