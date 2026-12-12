from fastapi import APIRouter, Depends
from loguru import logger
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ServiceUnavailableError
from src.db.session import get_db_session

health_router = APIRouter(prefix="/health", tags=["Health"])


@health_router.get("")
async def health_check():
    return {"status": "healthy", "message": "The API is up and running!"}


@health_router.get("/db")
async def database_health_check(db: AsyncSession = Depends(get_db_session)):
    """Verify database connectivity with a lightweight SELECT 1 query."""
    try:
        await db.execute(text("SELECT 1"))
    except Exception as exc:
        logger.exception(f"Database health check failed: {exc}")
        raise ServiceUnavailableError(
            "Database is unavailable",
            error_code="database_unavailable",
        ) from exc

    return {
        "status": "healthy",
        "database": "connected",
        "message": "Database is alive and responding!",
    }
