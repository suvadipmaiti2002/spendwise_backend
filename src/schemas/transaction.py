import uuid
from datetime import date, datetime
from pydantic import BaseModel, ConfigDict, Field
from decimal import Decimal
from enum import Enum

class TransactionType(str, Enum):
    INCOME = "INCOME"
    EXPENSE = "EXPENSE"

class TransactionCreate(BaseModel):
    title: str = Field(..., min_length=2, max_length=150)
    amount: Decimal = Field(..., gt=0)
    transaction_type: TransactionType = Field(..., description="Type of transaction: INCOME or EXPENSE")
    description: str | None 
    transaction_date: date
    category_id: uuid.UUID 


class TransactionUpdate(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=150)
    amount: Decimal | None = Field(None, gt=0)
    transaction_type: TransactionType | None = Field(None, description="Type of transaction: INCOME or EXPENSE")
    description: str | None 
    transaction_date: date | None
    category_id: uuid.UUID | None


class TransactionResponse(BaseModel):
    id: uuid.UUID
    title: str
    amount: Decimal
    transaction_type: TransactionType
    description: str | None
    transaction_date: date
    category_id: uuid.UUID
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)