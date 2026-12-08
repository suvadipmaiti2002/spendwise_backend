from fastapi import FastAPI, logger
from fastapi.middleware.cors import CORSMiddleware
from fastapi.concurrency import asynccontextmanager
from sqlalchemy import text
from src.db import engine,async_session
from src.api.v1.router import api_router
from loguru import logger

from src.db.migrations import run_migrations
from src.db.seed import seed_categories

@asynccontextmanager
async def lifespan(app: FastAPI):
    # Perform any startup tasks here (e.g., database connection, etc.)
    # check database connection
    try:
        logger.info("Starting up the application and checking database connection...")
        # run migrations
        await run_migrations()
        logger.info("Database migrations completed successfully.")
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
            logger.info("Database connection established.")

        # seed categories
        async with async_session() as db_session:    
            await seed_categories(db_session)
            logger.info("Database seeding completed successfully.")

        yield
    except Exception as e:
        logger.warning(f"Database connection failed: {e}")
        raise e
    finally:
        logger.info("Application shutdown initiated.")
        # Perform any cleanup tasks here (e.g., closing database connection, etc.)
        await engine.dispose()  # Dispose of the database engine when the app shuts down
        logger.info("Database engine disposed. Application shutdown complete.")


app = FastAPI(
    title="My FastAPI Application",
    description="A simple FastAPI application for managing expenses",
    version="1.0.0",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Adjust this to your frontend's origin in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
def read_root():
    return {"message": "Welcome to the FastAPI application!"}

app.include_router(api_router, prefix="/api/v1")

