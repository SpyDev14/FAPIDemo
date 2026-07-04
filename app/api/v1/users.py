from fastapi import APIRouter, Depends, Path

from app.modules.accounts.schemas import AccountRead, PaymentRead
from app.modules.accounts.service import AccountServiceDep
from app.modules.users import UserRead
from app.modules.auth import CurrentUserDep, get_current_user


router = APIRouter(
    prefix="/users",
    tags=["user"],
    dependencies=[Depends(get_current_user)],
)


@router.get("/me")
async def get_me(curr_user: CurrentUserDep) -> UserRead:
    return curr_user.as_read()


@router.get("/me/accounts")
async def get_my_accounts_list(
    curr_user: CurrentUserDep,
    service: AccountServiceDep,
) -> list[AccountRead]:
    accounts = await service.get_user_accounts(curr_user)
    return list(acc.as_read() for acc in accounts)


@router.get("/me/accounts/{account_id}")
async def get_my_account_detail(
    account_id: int,
    curr_user: CurrentUserDep,
    account_s: AccountServiceDep,
) -> AccountRead:
    account = await account_s.get_account_by_external_id_or_404(
        account_id, curr_user
    )
    return account.as_read()


@router.get("/me/accounts/{account_id}/payments")
async def get_my_account_payments(
    account_id: int,
    curr_user: CurrentUserDep,
    account_s: AccountServiceDep,
) -> list[PaymentRead]:
    account = await account_s.get_account_by_external_id_or_404(
        account_id, curr_user
    )
    payments = await account_s.get_account_payments(account, curr_user)
    return list(p.as_read() for p in payments)
