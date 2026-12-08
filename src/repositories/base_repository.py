from typing import Generic, TypeVar,Any
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession


from src.db.base import Base

ModelType = TypeVar("ModelType", bound=Base)

class BaseRepository(Generic[ModelType]):
    def __init__(self, model: type[ModelType], db: AsyncSession):
        self.model = model
        self.db = db

    # create a new record
    async def create(self, data: dict[str,any]) -> ModelType:
        obj = self.model(**data)

        self.db.add(obj)

        await self.db.flush()
        await self.db.refresh(obj)
        return obj 

    async def get_by_id(self, id: UUID) -> ModelType | None:
        query = select(self.model).where(self.model.id == id)
        result = await self.db.execute(query)
        return result.scalar_one_or_none()

    async def get_all(
        self,
        page: int = 1,
        limit: int = 10
    ) -> dict:

        offset = (page - 1) * limit

        # Fetch paginated records
        result = await self.db.execute(
            select(self.model)
            .offset(offset)
            .limit(limit)
        )

        items = list(result.scalars().all())

        # Get total number of records
        count_result = await self.db.execute(
            select(func.count()).select_from(self.model)
        )

        total = count_result.scalar_one()

        return {
            "items": items,
            "total": total,
            "page": page,
            "limit": limit,
            "total_pages": (total + limit - 1) // limit
        }

    async def update(self, id: UUID, data: dict[str, Any]) -> ModelType | None:
        obj = await self.get_by_id(id)
        if not obj:
            return None

        for key, value in data.items():
            setattr(obj, key, value)

        await self.db.flush()
        await self.db.refresh(obj)
        return obj

    async def delete(self, id: UUID) -> bool:
        obj = await self.get_by_id(id)
        if not obj:
            return False

        await self.db.delete(obj)
        await self.db.flush()
        return True