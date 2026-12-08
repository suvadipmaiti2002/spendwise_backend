import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class CategoryCreate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class CategoryUpdate(BaseModel):
    name: str = Field(min_length=2, max_length=100)


class CategoryResponse(BaseModel):
    id: uuid.UUID
    name: str
    user_id: uuid.UUID | None
    is_default: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)