
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Category


DEFAULT_CATEGORIES = [
    "Salary",
    "Freelance",
    "Business",
    "Investment",
    "Other Income",
    "Food",
    "Shopping",
    "Travel",
    "Rent",
    "Bills",
    "Healthcare",
    "Education",
    "Entertainment",
    "Other Expense",
]


async def seed_categories(db: AsyncSession):
    try:
        for category_name in DEFAULT_CATEGORIES:
            result = await db.execute(
                select(Category).where(
                    Category.name == category_name,
                    Category.user_id.is_(None),
                )
            )

            existing_category = result.scalar_one_or_none()

            if existing_category is None:
                category = Category(
                    name=category_name,
                    user_id=None,
                    is_default=True,
                )
                db.add(category)

        await db.commit()

    except Exception:
        await db.rollback()
        raise
