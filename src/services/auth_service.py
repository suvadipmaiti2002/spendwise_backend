
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from src.core.security import (
    hash_password,
    verify_password,
    create_access_token,
)
from src.repositories.user_repository import UserRepository
from src.schemas.user import UserRegister, UserLogin


class AuthService:
    def __init__(self, db: AsyncSession):
        self.db = db
        self.user_repository = UserRepository(db)

    async def register_user(self, user_data: UserRegister):
        try:
            # 1. Check whether email already exists
            existing_user = await self.user_repository.get_by_email(
                user_data.email
            )

            if existing_user:
                raise ValueError("Email already registered")

            # 2. Hash the password
            hashed_password = hash_password(user_data.password)

            # 3. Create user (repository internally calls flush)
            user = await self.user_repository.create({
                "email": user_data.email,
                "hashed_password": hashed_password,
            })

            # 4. Commit the transaction
            await self.db.commit()

            return user

        except Exception:
            # Undo pending database changes if anything fails
            await self.db.rollback()
            raise

    async def login_user(self, login_data: UserLogin):
        user = await self.user_repository.get_by_email(login_data.email)

        if not user:
            raise ValueError("Invalid email or password")

        is_valid = verify_password(
            login_data.password,
            user.hashed_password,
        )

        if not is_valid:
            raise ValueError("Invalid email or password")

        access_token = create_access_token(user.id)

        return {
            "access_token": access_token,
            "token_type": "bearer",
        }

    async def get_user_by_id(self, user_id: UUID):
        return await self.user_repository.get_by_id(user_id)
