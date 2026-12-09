from datetime import date
from uuid import UUID

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import User
from src.db.session import get_db_session
from src.dependencies.auth import get_current_user
from src.schemas.transaction import (
    TransactionCreate,
    TransactionResponse,
    TransactionType,
    TransactionUpdate,
)
from src.services.transaction_service import TransactionService

router = APIRouter(
    prefix="/transactions",
    tags=["Transactions"],
)


# CREATE transaction
@router.post(
    "/",
    response_model=TransactionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_transaction(
    transaction_data: TransactionCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = TransactionService(db)
    return await service.create_transaction(current_user.id, transaction_data)


# GET all transactions with filters and pagination
@router.get("/")
async def get_transactions(
    page: int = Query(default=1, ge=1),
    limit: int = Query(default=10, ge=1, le=100),
    transaction_type: TransactionType | None = None,
    category_id: UUID | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = TransactionService(db)
    return await service.get_transactions(
        user_id=current_user.id,
        page=page,
        limit=limit,
        transaction_type=transaction_type,
        category_id=category_id,
        start_date=start_date,
        end_date=end_date,
    )


# GET transaction by ID
@router.get("/{transaction_id}", response_model=TransactionResponse)
async def get_transaction(
    transaction_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = TransactionService(db)
    return await service.get_transaction(transaction_id, current_user.id)


# UPDATE transaction
@router.patch(
    "/{transaction_id}",
    response_model=TransactionResponse,
)
async def update_transaction(
    transaction_id: UUID,
    transaction_data: TransactionUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = TransactionService(db)
    return await service.update_transaction(
        transaction_id,
        current_user.id,
        transaction_data,
    )


# DELETE transaction
@router.delete("/{transaction_id}")
async def delete_transaction(
    transaction_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = TransactionService(db)
    await service.delete_transaction(transaction_id, current_user.id)
    return {"message": "Transaction deleted successfully"}
