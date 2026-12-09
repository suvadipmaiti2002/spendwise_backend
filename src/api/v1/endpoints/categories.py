from uuid import UUID

from fastapi import APIRouter, Depends, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.core.exceptions import ConflictError
from src.db.models import User
from src.db.session import get_db_session
from src.dependencies.auth import get_current_user
from src.schemas.category import (
    CategoryCreate,
    CategoryResponse,
    CategoryUpdate,
)
from src.services.category_service import CategoryService

categories_router = APIRouter(prefix="/categories", tags=["Categories"])


# GET all categories
@categories_router.get("/", response_model=list[CategoryResponse])
async def get_categories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)
    return await service.get_categories(current_user.id)


# CREATE category
@categories_router.post(
    "/",
    response_model=CategoryResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_category(
    category_data: CategoryCreate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)
    return await service.create_category(current_user.id, category_data)


# GET category by ID
@categories_router.get("/{category_id}", response_model=CategoryResponse)
async def get_category(
    category_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)
    return await service.get_category(category_id, current_user.id)


# UPDATE category
@categories_router.patch("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: UUID,
    category_data: CategoryUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)
    return await service.update_category(category_id, current_user.id, category_data)


# DELETE category
@categories_router.delete("/{category_id}")
async def delete_category(
    category_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)
    try:
        await service.delete_category(category_id, current_user.id)
        return {"message": "Category deleted successfully"}
    except IntegrityError as exc:
        raise ConflictError(
            "Cannot delete category because transactions are associated with it",
            error_code="category_in_use",
        ) from exc
