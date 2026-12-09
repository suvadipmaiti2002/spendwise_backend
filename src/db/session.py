from collections.abc import AsyncGenerator

from loguru import logger
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker

from src.core.config import settings

# create an async engine
engine = create_async_engine(settings.DATABASE_URL, echo=settings.DEBUG, pool_size=5, max_overflow=10, pool_timeout=30, pool_recycle=1800, pool_pre_ping=True)

# create an async sessionmaker whenever a request is made to the database, it will create a new session
async_session = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession,autoflush=False)


# dependency function to get the async session
async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    async with async_session() as session:
        try:
            yield session
        except Exception as e:
            await session.rollback()
            raise e
        finally:
            await session.close()
            logger.debug("Database session closed.")