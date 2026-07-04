from fastapi import APIRouter

from app.modules.accounts.schemas import PaymentWebhookData
from app.modules.accounts.service import AccountServiceDep
from app.core.schemas import DetailedResponce


router = APIRouter(prefix="/webhooks", tags=["webhooks"])


@router.post("/payment")
async def payment(
    data: PaymentWebhookData,
    account_s: AccountServiceDep,
) -> DetailedResponce:
    processed = await account_s.try_process_payment(data)
    return DetailedResponce(
        detail="Successful processed" if processed else "Processed already"
    )
