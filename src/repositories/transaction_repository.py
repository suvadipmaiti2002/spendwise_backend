from datetime import date
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Transaction
from src.repositories.base_repository import BaseRepository
from src.schemas.transaction import TransactionType


class TransactionRepository(BaseRepository[Transaction]):

    def __init__(self, db: AsyncSession):
        super().__init__(Transaction, db)

    async def get_user_transactions(
        self,
        user_id: UUID,
        page: int = 1,
        limit: int = 10,
        transaction_type: TransactionType | None = None,
        category_id: UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None
    ) -> dict:

   
        query = select(Transaction).where(Transaction.user_id == user_id)

        # apply filters based on provided parameters
        if transaction_type:
            query = query.where(Transaction.transaction_type == transaction_type)
        if category_id:
            query = query.where(Transaction.category_id == category_id)
        if start_date:
            query = query.where(Transaction.transaction_date >= start_date)
        if end_date:
            query = query.where(Transaction.transaction_date <= end_date)

        # calculate total number of records matching the filters
        count_query = select(func.count()).select_from(query.subquery())
        count_result = await self.db.execute(count_query)
        total = count_result.scalar_one()


        # apply pagination
        offset = (page - 1) * limit

        query = (
            query.order_by(
                Transaction.transaction_date.desc(),
                Transaction.id.desc()
            ).offset(offset).limit(limit)
        )

        result = await self.db.execute(query)
        items = list(result.scalars().all())

        return {
            "items": items,
            "total": total,
            "page": page,
            "limit": limit,
            "total_pages": (total + limit - 1) // limit
        }
    async def get_user_transaction(
        self,
        transaction_id: UUID,
        user_id: UUID
    ) -> Transaction | None:

        result = await self.db.execute(
            select(Transaction).where(
                Transaction.id == transaction_id,
                Transaction.user_id == user_id
            )
        )

        return result.scalar_one_or_none()