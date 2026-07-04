from typing import Sequence

from fastapi import APIRouter, Depends
from sqlalchemy import select, update
from sqlalchemy.orm import selectinload

from app.core.database import AsyncDBSessionDep
from app.modules.accounts.service import AccountServiceDep
from app.modules.auth import get_current_admin
from app.modules.users import (
    User,
    UserRead,
    UserCreate,
    UserUpdate,
    UserServiceDep,
)
from app.modules.accounts.schemas import AccountRead, PaymentRead
from app.modules.accounts.models import Account
from app.utils.orm.shortcuts import get_by_id_or_404, get_or_404
from app.core.schemas import DetailedResponce


router = APIRouter(
    prefix="/admin",
    dependencies=[Depends(get_current_admin)],
    tags=["admin"],
)


class UserAdminRead(UserRead):
    is_active: bool
    accounts: Sequence[AccountRead] = ()


# TODO: переписать всё на fastcrud
# TODO: добавить FSP


# MARK: Users
@router.get("/users")
async def get_users(db: AsyncDBSessionDep) -> list[UserAdminRead]:
    stmt = select(User).options(selectinload(User.accounts))
    result = await db.execute(stmt)
    users = result.scalars().all()
    return [
        UserAdminRead.model_validate(u, from_attributes=True) for u in users
    ]


@router.post("/users")
async def create_user(
    data: UserCreate, user_s: UserServiceDep
) -> UserAdminRead:
    user = await user_s.create_user(data)
    return UserAdminRead.model_validate(user, from_attributes=True)


@router.get("/users/{user_id}")
async def get_user(user_id: int, db: AsyncDBSessionDep) -> UserAdminRead:
    stmt = (
        select(User)
        .where(User.id == user_id)
        .options(selectinload(User.accounts))
    )
    user = await get_or_404(stmt, f"User by id {user_id} does not exists", db)
    return UserAdminRead.model_validate(user, from_attributes=True)


@router.patch("/users/{user_id}")
async def update_user(
    user_id: int,
    data: UserUpdate,
    db: AsyncDBSessionDep,
) -> UserAdminRead:
    user = await get_by_id_or_404(User, user_id, db)

    update_data = data.model_dump(exclude_unset=True)
    if update_data:
        await db.execute(
            update(User).where(User.id == user_id).values(**update_data)
        )
        await db.commit()
        await db.refresh(user)
    return UserAdminRead.model_validate(user, from_attributes=True)


@router.post("/users/{user_id}/deactivate")
async def deactivate_user(
    user_id: int, user_s: UserServiceDep, db: AsyncDBSessionDep
) -> DetailedResponce:
    user = await get_by_id_or_404(User, user_id, db)
    await user_s.deactivate_user(user)
    return DetailedResponce(detail="User deactivated")


# MARK: Accounts
@router.get("/users/{user_id}/accounts")
async def get_user_accounts(
    user_id: int,
    db: AsyncDBSessionDep,
) -> list[AccountRead]:
    await get_by_id_or_404(User, user_id, db)

    stmt = select(Account).where(Account.user_id == user_id)
    result = await db.execute(stmt)
    accounts = result.scalars().all()
    return [
        AccountRead.model_validate(acc, from_attributes=True)
        for acc in accounts
    ]


@router.get("/users/{user_id}/accounts/{account_external_id}")
async def get_user_account(
    user_id: int,
    account_external_id: int,
    account_s: AccountServiceDep,
    db: AsyncDBSessionDep,
) -> AccountRead:
    user = await get_by_id_or_404(User, user_id, db)
    account = await account_s.get_account_by_external_id_or_404(
        account_external_id, user
    )
    return AccountRead.model_validate(account, from_attributes=True)


# MARK: Payments
@router.get("/users/{user_id}/accounts/{account_external_id}/payments")
async def get_account_payments(
    user_id: int,
    account_external_id: int,
    account_s: AccountServiceDep,
    db: AsyncDBSessionDep,
) -> list[PaymentRead]:
    user = await get_by_id_or_404(User, user_id, db)
    account = await account_s.get_account_by_external_id_or_404(
        account_external_id, user
    )
    payments = await account_s.get_account_payments(account, user)
    return [
        PaymentRead.model_validate(p, from_attributes=True) for p in payments
    ]


@router.get(
    "/users/{user_id}/accounts/{account_external_id}/payments/{payment_id}"
)
async def get_account_payment(
    user_id: int,
    account_external_id: int,
    payment_id: int,
    account_s: AccountServiceDep,
    db: AsyncDBSessionDep,
) -> PaymentRead:
    user = await get_by_id_or_404(User, user_id, db)
    account = await account_s.get_account_by_external_id_or_404(
        account_external_id, user
    )
    payment = await account_s.get_account_payment_or_404(
        payment_id, account, user
    )
    return PaymentRead.model_validate(payment, from_attributes=True)
