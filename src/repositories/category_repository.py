from src.db.models import Category
from src.repositories.base_repository import BaseRepository
from sqlalchemy import  select, or_
from uuid import UUID

class CategoryRepository(BaseRepository[Category]):

    def __init__(self, db):
        super().__init__(Category, db)

    async def get_user_categories(
            self,
            user_id: UUID
        ) -> list[Category]:

            result = await self.db.execute(
                select(Category)
                .where(
                    or_(
                        Category.user_id == user_id,
                        Category.user_id.is_(None)
                    )
                )
                .order_by(Category.name.asc())
            )

            return list(result.scalars().all())

    
    
    async def get_user_category(
        self,
        category_id: UUID,
        user_id: UUID
    ) -> Category | None:

        result = await self.db.execute(
            select(Category).where(
                Category.id == category_id,
                or_(
                    Category.user_id == user_id,
                    Category.user_id.is_(None)
                )
            )
        )

        return result.scalar_one_or_none() 