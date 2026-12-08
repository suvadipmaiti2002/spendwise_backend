from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.session import get_db_session
from src.db.models import User
from src.dependencies.auth import get_current_user
from src.services.dashboard_service import DashboardService


dashboard_router = APIRouter(
    prefix="/dashboard",
    tags=["Dashboard"]
)


@dashboard_router.get("/summary")
async def get_dashboard_summary(
    start_date: date = Query(...),
    end_date: date = Query(...),
    group_by: str = Query(default="week"),

    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = DashboardService(db)

    try:
        return await service.get_dashboard_summary(
            user_id=current_user.id,
            start_date=start_date,
            end_date=end_date,
            group_by=group_by,
        )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )