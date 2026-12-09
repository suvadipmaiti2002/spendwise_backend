import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


def _strip_and_validate_name(value: str) -> str:
    cleaned = value.strip()
    if len(cleaned) < 2:
        raise ValueError("Category name must be at least 2 characters")
    if len(cleaned) > 100:
        raise ValueError("Category name must be at most 100 characters")
    return cleaned


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _strip_and_validate_name(value)


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)

    @field_validator("name")
    @classmethod
    def normalize_name(cls, value: str) -> str:
        return _strip_and_validate_name(value)


class CategoryResponse(BaseModel):
    id: uuid.UUID
    name: str
    user_id: uuid.UUID | None
    is_default: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
