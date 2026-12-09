from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import BadRequestError
from src.repositories.dashboard_repository import DashboardRepository


class DashboardService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self.dashboard_repository = DashboardRepository(db)

    async def get_dashboard_summary(
        self,
        user_id: UUID,
        start_date: date,
        end_date: date,
        group_by: str = "week",
    ) -> dict:

        # 1. Validate date range
        if start_date > end_date:
            raise BadRequestError(
                "Start date cannot be after end date",
                error_code="invalid_date_range",
            )

        # 2. Validate chart grouping
        allowed_grouping = ["day", "week", "month"]

        if group_by not in allowed_grouping:
            raise BadRequestError(
                "Invalid group_by. Allowed values: day, week, month",
                error_code="invalid_group_by",
            )

        # 3. Get summary
        summary = await self.dashboard_repository.get_summary(
            user_id, start_date, end_date
        )

        # 4. Get category breakdown
        category_breakdown = (
            await self.dashboard_repository.get_category_breakdown(
                user_id, start_date, end_date
            )
        )

        # 5. Get chart data
        chart_data = await self.dashboard_repository.get_chart_data(
            user_id, start_date, end_date, group_by
        )

        # 6. Get recent transactions
        recent_transactions = (
            await self.dashboard_repository.get_recent_transactions(
                user_id, start_date, end_date
            )
        )

        # 7. Format recent transactions
        recent_transaction_data = []

        for item in recent_transactions:
            transaction = item["transaction"]

            recent_transaction_data.append({
                "id": transaction.id,
                "title": transaction.title,
                "amount": transaction.amount,
                "transaction_type": transaction.transaction_type,
                "transaction_date": transaction.transaction_date,
                "category_name": item["category_name"],
            })

        # 8. Return complete dashboard data
        return {
            "period": {
                "start_date": start_date,
                "end_date": end_date,
                "group_by": group_by,
            },
            "summary": summary,
            "category_breakdown": category_breakdown,
            "chart": chart_data,
            "recent_transactions": recent_transaction_data,
        }
