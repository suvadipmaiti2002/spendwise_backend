from datetime import date
from uuid import UUID

from sqlalchemy import DateTime, case, cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Category, Transaction
from src.repositories.base_repository import BaseRepository
from src.schemas.transaction import TransactionType


class DashboardRepository(BaseRepository[Transaction]):

    def __init__(self, db: AsyncSession):
        super().__init__(Transaction, db)

    async def get_summary(
        self,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> dict:

        query = select(
            func.coalesce(
                func.sum(
                    case(
                        (
                            Transaction.transaction_type == TransactionType.INCOME,
                            Transaction.amount,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("total_income"),

            func.coalesce(
                func.sum(
                    case(
                        (
                            Transaction.transaction_type == TransactionType.EXPENSE,
                            Transaction.amount,
                        ),
                        else_=0,
                    )
                ),
                0,
            ).label("total_expense"),
        ).where(
            Transaction.user_id == user_id,
            Transaction.transaction_date >= start_date,
            Transaction.transaction_date <= end_date,
        )

        result = await self.db.execute(query)
        row = result.one()

        total_income = row.total_income
        total_expense = row.total_expense

        return {
            "total_income": total_income,
            "total_expense": total_expense,
            "net_savings": total_income - total_expense,
        }

    async def get_category_breakdown(
        self,
        user_id: UUID,
        start_date: date,
        end_date: date,
    ) -> list[dict]:

        query = (
            select(
                Category.name.label("category_name"),
                Transaction.transaction_type,
                func.sum(Transaction.amount).label("total"),
            )
            .join(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.user_id == user_id,
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date,
            )
            .group_by(
                Category.name,
                Transaction.transaction_type,
            )
            .order_by(func.sum(Transaction.amount).desc())
        )

        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "category_name": row.category_name,
                "transaction_type": row.transaction_type,
                "total": row.total,
            }
            for row in rows
        ]

    async def get_chart_data(
        self,
        user_id: UUID,
        start_date: date,
        end_date: date,
        group_by: str,
    ) -> list[dict]:

        period = func.date_trunc(
            group_by,
            cast(Transaction.transaction_date, DateTime),
        ).label("period")

        query = (
            select(
                period,
                func.coalesce(
                    func.sum(
                        case(
                            (
                                Transaction.transaction_type == TransactionType.INCOME,
                                Transaction.amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("income"),
                func.coalesce(
                    func.sum(
                        case(
                            (
                                Transaction.transaction_type == TransactionType.EXPENSE,
                                Transaction.amount,
                            ),
                            else_=0,
                        )
                    ),
                    0,
                ).label("expense"),
            )
            .where(
                Transaction.user_id == user_id,
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date,
            )
            .group_by(period)
            .order_by(period)
        )

        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "period": row.period,
                "income": row.income,
                "expense": row.expense,
            }
            for row in rows
        ]

    async def get_recent_transactions(
        self,
        user_id: UUID,
        start_date: date,
        end_date: date,
        limit: int = 5,
    ) -> list[dict]:

        query = (
            select(Transaction, Category.name.label("category_name"))
            .join(Category, Transaction.category_id == Category.id)
            .where(
                Transaction.user_id == user_id,
                Transaction.transaction_date >= start_date,
                Transaction.transaction_date <= end_date,
            )
            .order_by(
                Transaction.transaction_date.desc(),
                Transaction.created_at.desc(),
            )
            .limit(limit)
        )

        result = await self.db.execute(query)
        rows = result.all()

        return [
            {
                "transaction": row[0],
                "category_name": row.category_name,
            }
            for row in rows
        ]