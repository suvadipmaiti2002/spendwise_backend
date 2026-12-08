import uuid
from datetime import datetime
from pydantic import BaseModel, ConfigDict, EmailStr, Field 

class UserRegister(BaseModel):
    email: EmailStr = Field(..., description="The email address of the user")
    password: str = Field(..., description="The password of the user", min_length=8, max_length=128)

class UserLogin(BaseModel):
    email: EmailStr = Field(..., description="The email address of the user")
    password: str = Field(..., description="The password of the user", min_length=8, max_length=128)

class UserResponse(BaseModel):
    id: uuid.UUID
    email: EmailStr
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(
        from_attributes=True
    )