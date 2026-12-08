from .health import health_router
from .auth import auth_router
from .categories import categories_router
from .dashboard import dashboard_router
from .transactions import router as transactions_router
__all__ = ["health_router", "auth_router", "categories_router", "dashboard_router", "transactions_router"]