
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException,  status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from src.api.v1 import router
from src.db.session import get_db_session
from src.db.models import User
from src.dependencies.auth import get_current_user
from src.schemas.category import (
    CategoryCreate,
    CategoryUpdate,
    CategoryResponse,
)
from src.services.category_service import CategoryService
from loguru import logger

categories_router = APIRouter(prefix="/categories", tags=["Categories"])


# GET all categories
@categories_router.get("/", response_model=list[CategoryResponse])
async def get_categories(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    try:
        service = CategoryService(db)
        return await service.get_categories(current_user.id)
    except Exception as exc:
        logger.error(f"Error fetching categories: {exc}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )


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
    try:
        return await service.create_category(
            current_user.id,
            category_data,
        )
    
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        )


# GET category by ID
@categories_router.get("/{category_id}", response_model=CategoryResponse)
async def get_category(
    category_id: UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)

    try:
        return await service.get_category(category_id, current_user.id)

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=str(exc),
        )


# UPDATE category
@categories_router.patch("/{category_id}", response_model=CategoryResponse)
async def update_category(
    category_id: UUID,
    category_data: CategoryUpdate,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db_session),
):
    service = CategoryService(db)

    try:
        return await service.update_category(
            category_id,
            current_user.id,
            category_data,
        )

    except ValueError as exc:
        message = str(exc)

        if message == "Category not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=message,
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=message,
        )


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

    except ValueError as exc:
        message = str(exc)

        if message == "Category not found":
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=message,
            )

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=message,
        )

    except IntegrityError:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Cannot delete category because transactions are associated with it",
        )
