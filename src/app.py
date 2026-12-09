from fastapi import FastAPI
from fastapi.concurrency import asynccontextmanager
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger
from sqlalchemy import text

from src.api.v1.router import api_router
from src.core.config import settings
from src.core.exception_handlers import register_exception_handlers
from src.core.logging import configure_logging
from src.db import async_session, engine
from src.db.migrations import run_migrations
from src.db.seed import seed_categories

configure_logging()


@asynccontextmanager
async def lifespan(app: FastAPI):
    try:
        logger.info("Starting up the application and checking database connection...")
        await run_migrations()
        logger.info("Database migrations completed successfully.")
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            logger.info("Database connection established.")

        async with async_session() as db_session:
            await seed_categories(db_session)
            logger.info("Database seeding completed successfully.")

        yield
    except Exception as e:
        logger.exception(f"Application startup failed: {e}")
        raise e
    finally:
        logger.info("Application shutdown initiated.")
        await engine.dispose()
        logger.info("Database engine disposed. Application shutdown complete.")


app = FastAPI(
    title="My FastAPI Application",
    description="A simple FastAPI application for managing expenses",
    version="1.0.0",
    lifespan=lifespan,
)

register_exception_handlers(app)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
def read_root():
    return {"message": "Welcome to the FastAPI application!"}


app.include_router(api_router, prefix="/api/v1")
