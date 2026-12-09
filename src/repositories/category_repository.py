from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Category
from src.repositories.base_repository import BaseRepository


class CategoryRepository(BaseRepository[Category]):

    def __init__(self, db: AsyncSession):
        super().__init__(Category, db)

    async def get_user_categories(
        self,
        user_id: UUID,
    ) -> list[Category]:
        result = await self.db.execute(
            select(Category)
            .where(
                or_(
                    Category.user_id == user_id,
                    Category.user_id.is_(None),
                )
            )
            .order_by(Category.name.asc())
        )
        return list(result.scalars().all())

    async def get_user_category(
        self,
        category_id: UUID,
        user_id: UUID,
    ) -> Category | None:
        result = await self.db.execute(
            select(Category).where(
                Category.id == category_id,
                or_(
                    Category.user_id == user_id,
                    Category.user_id.is_(None),
                ),
            )
        )
        return result.scalar_one_or_none()

    async def get_existing_by_name(
        self,
        user_id: UUID,
        name: str,
        exclude_category_id: UUID | None = None,
    ) -> Category | None:
        """Find a matching category (case-insensitive) owned by the user or system default."""
        query = select(Category).where(
            func.lower(Category.name) == name.strip().lower(),
            or_(
                Category.user_id == user_id,
                Category.user_id.is_(None),
            ),
        )
        if exclude_category_id is not None:
            query = query.where(Category.id != exclude_category_id)

        result = await self.db.execute(query)
        return result.scalar_one_or_none()
