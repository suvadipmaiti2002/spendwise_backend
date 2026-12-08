
from datetime import date
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.repositories.transaction_repository import TransactionRepository
from src.repositories.category_repository import CategoryRepository

from src.schemas.transaction import (
    TransactionCreate,
    TransactionUpdate,
    TransactionType,
)


class TransactionService:

    def __init__(self, db: AsyncSession):
        self.db = db
        self.transaction_repository = TransactionRepository(db)
        self.category_repository = CategoryRepository(db)

    # CREATE transaction
    async def create_transaction(
        self,
        user_id: UUID,
        transaction_data: TransactionCreate,
    ):
        # Check whether category belongs to user or is a system category
        category = await self.category_repository.get_user_category(
            transaction_data.category_id,
            user_id,
        )

        if category is None:
            raise ValueError("Invalid category")

        try:
            transaction = await self.transaction_repository.create({
                "title": transaction_data.title,
                "amount": transaction_data.amount,
                "transaction_type": transaction_data.transaction_type,
                "description": transaction_data.description,
                "transaction_date": transaction_data.transaction_date,
                "category_id": transaction_data.category_id,
                "user_id": user_id,
            })

            await self.db.commit()
            return transaction

        except Exception:
            await self.db.rollback()
            raise

    # GET all transactions with filters and pagination
    async def get_transactions(
        self,
        user_id: UUID,
        page: int = 1,
        limit: int = 10,
        transaction_type: TransactionType | None = None,
        category_id: UUID | None = None,
        start_date: date | None = None,
        end_date: date | None = None,
    ):
        if start_date and end_date and start_date > end_date:
            raise ValueError("Start date cannot be after end date")

        return await self.transaction_repository.get_user_transactions(
            user_id=user_id,
            page=page,
            limit=limit,
            transaction_type=transaction_type,
            category_id=category_id,
            start_date=start_date,
            end_date=end_date,
        )

    # GET transaction by ID
    async def get_transaction(
        self,
        transaction_id: UUID,
        user_id: UUID,
    ):
        transaction = await self.transaction_repository.get_user_transaction(
            transaction_id,
            user_id,
        )

        if transaction is None:
            raise ValueError("Transaction not found")

        return transaction

    # UPDATE transaction
    async def update_transaction(
        self,
        transaction_id: UUID,
        user_id: UUID,
        transaction_data: TransactionUpdate,
    ):
        # First check transaction ownership
        transaction = await self.transaction_repository.get_user_transaction(
            transaction_id,
            user_id,
        )

        if transaction is None:
            raise ValueError("Transaction not found")

        # Get only the fields provided in the request
        update_data = transaction_data.model_dump(exclude_unset=True)

        # Validate category if user is changing it
        if "category_id" in update_data:
            category_id = update_data["category_id"]

            if category_id is None:
                raise ValueError("Category cannot be empty")

            category = await self.category_repository.get_user_category(
                category_id,
                user_id,
            )

            if category is None:
                raise ValueError("Invalid category")

        try:
            updated_transaction = await self.transaction_repository.update(
                transaction_id,
                update_data,
            )

            await self.db.commit()
            return updated_transaction

        except Exception:
            await self.db.rollback()
            raise

    # DELETE transaction
    async def delete_transaction(
        self,
        transaction_id: UUID,
        user_id: UUID,
    ):
        # First check transaction ownership
        transaction = await self.transaction_repository.get_user_transaction(
            transaction_id,
            user_id,
        )

        if transaction is None:
            raise ValueError("Transaction not found")

        try:
            await self.transaction_repository.delete(transaction_id)

            await self.db.commit()
            return True

        except Exception:
            await self.db.rollback()
            raise
