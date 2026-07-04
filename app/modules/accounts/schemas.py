from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

from app.core.types import Money


class AccountRead(BaseModel):
    external_id: int
    balance: Money


class PaymentRead(BaseModel):
    amount: Money
    created_at: datetime


class PaymentWebhookData(BaseModel):
    user_id: int
    account_id: int
    transaction_id: UUID
    amount: Money
    signature: str
