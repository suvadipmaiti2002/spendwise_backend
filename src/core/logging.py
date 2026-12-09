import sys

from loguru import logger

from src.core.config import settings


def configure_logging() -> None:
    """Configure structured Loguru output according to DEBUG setting."""
    logger.remove()
    level = "DEBUG" if settings.DEBUG else "INFO"
    logger.add(
        sys.stderr,
        level=level,
        format=(
            "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
            "<level>{level: <8}</level> | "
            "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - "
            "<level>{message}</level>"
        ),
        backtrace=settings.DEBUG,
        diagnose=settings.DEBUG,
    )
