from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import EmailOtp
from src.repositories.base_repository import BaseRepository


class EmailOtpRepository(BaseRepository[EmailOtp]):
    def __init__(self, db: AsyncSession):
        super().__init__(EmailOtp, db)

    async def get_latest_active(
        self,
        user_id: UUID,
        purpose: str,
    ) -> EmailOtp | None:
        result = await self.db.execute(
            select(EmailOtp)
            .where(
                EmailOtp.user_id == user_id,
                EmailOtp.purpose == purpose,
                EmailOtp.consumed_at.is_(None),
            )
            .order_by(EmailOtp.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def get_latest(
        self,
        user_id: UUID,
        purpose: str,
    ) -> EmailOtp | None:
        result = await self.db.execute(
            select(EmailOtp)
            .where(
                EmailOtp.user_id == user_id,
                EmailOtp.purpose == purpose,
            )
            .order_by(EmailOtp.created_at.desc())
            .limit(1)
        )
        return result.scalar_one_or_none()

    async def invalidate_active(self, user_id: UUID, purpose: str) -> None:
        now = datetime.now(timezone.utc)
        await self.db.execute(
            update(EmailOtp)
            .where(
                EmailOtp.user_id == user_id,
                EmailOtp.purpose == purpose,
                EmailOtp.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
