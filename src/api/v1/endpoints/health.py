from fastapi import APIRouter

health_router = APIRouter(prefix="/health", tags=["Health"])


@health_router.get("")
async def health_check():
    return {"status": "healthy", "message": "The API is up and running!"}
