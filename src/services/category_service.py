
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.repositories.category_repository import CategoryRepository
from src.schemas.category import CategoryCreate, CategoryUpdate


class CategoryService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.category_repository = CategoryRepository(db)

    async def get_categories(self, user_id: UUID):
        return await self.category_repository.get_user_categories(user_id)

    async def create_category(
        self,
        user_id: UUID,
        category_data: CategoryCreate,
    ):
        try:
            category = await self.category_repository.create({
                "name": category_data.name,
                "user_id": user_id,
                "is_default": False,
            })

            await self.db.commit()
            return category

        except Exception:
            await self.db.rollback()
            raise

    async def get_category(
        self,
        category_id: UUID,
        user_id: UUID,
    ):
        category = await self.category_repository.get_user_category(
            category_id,
            user_id,
        )

        if category is None:
            raise ValueError("Category not found")

        return category
    async def update_category(
        self,
        category_id: UUID,
        user_id: UUID,
        category_data: CategoryUpdate,
    ):
        category = await self.category_repository.get_user_category(
            category_id,
            user_id,
        )

        if category is None:
            raise ValueError("Category not found")

        if category.is_default:
            raise ValueError("Default categories cannot be updated")

        try:
            updated_category = await self.category_repository.update(
                category_id,
                category_data.model_dump(exclude_unset=True),
            )

            await self.db.commit()
            return updated_category

        except Exception:
            await self.db.rollback()
            raise

    async def delete_category(
        self,
        category_id: UUID,
        user_id: UUID,
    ):
        category = await self.category_repository.get_user_category(
            category_id,
            user_id,
        )

        if category is None:
            raise ValueError("Category not found")

        if category.is_default:
            raise ValueError("Default categories cannot be deleted")

        try:
            success = await self.category_repository.delete(category_id)

            if not success:
                raise ValueError("Failed to delete category")

            await self.db.commit()
            return success

        except Exception:
            await self.db.rollback()
            raise