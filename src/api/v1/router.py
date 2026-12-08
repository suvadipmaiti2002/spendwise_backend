from fastapi import APIRouter
from src.api.v1.endpoints import health_router ,auth_router, categories_router,dashboard_router,transactions_router

api_router = APIRouter()

api_router.include_router(health_router)
api_router.include_router(auth_router)
api_router.include_router(categories_router)
api_router.include_router(dashboard_router)
api_router.include_router(transactions_router)
