"""Load dev fixtures into the database. Idempotent: skips existing rows."""

import asyncio, json
from decimal import Decimal
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import BASE_DIR
from app.core.database import _async_session_maker, disabled_engine_echo
from app.core.security import hash_password_sync
from app.modules.accounts.models import Account
from app.modules.users import User


FIXTURES_DIR = BASE_DIR / "fixtures"


async def _load(name: str, dir: Path | str = "") -> list[dict[str, Any]]:
    path = FIXTURES_DIR / dir / f"{name}.json"
    if not path.exists():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


async def _seed_users(session: AsyncSession, rows: list[dict[str, Any]]) -> dict[str, User]:
    by_email: dict[str, User] = {}
    for row in rows:
        email = row["email"]
        existing = await session.scalar(select(User).where(User.email == email))
        if existing:
            print(f"  = user {email} (exists, id={existing.id})")
            by_email[email] = existing
            continue
        user = User(
            email=email,
            full_name=row["full_name"],
            hashed_password=hash_password_sync(row["password"]),
            role=row.get("role"),
        )
        session.add(user)
        await session.flush()
        print(f"  + user {email} (id={user.id})")
        by_email[email] = user
    return by_email


async def _seed_accounts(
    session: AsyncSession,
    rows: list[dict[str, Any]],
    users: dict[str, User],
) -> None:
    for row in rows:
        user = users.get(row["user_email"])
        if user is None:
            print(f"  ! account for {row['user_email']} skipped: user not found")
            continue
        exists = await session.scalar(
            select(Account).where(Account.user_id == user.id)
        )
        if exists:
            print(f"  = account for {row['user_email']} (exists, id={exists.id})")
            continue
        account = Account(user_id=user.id, balance=Decimal(row.get("balance", "0")), external_id = row["external_id"])
        session.add(account)
        await session.flush()
        print(f"  + account for {row['user_email']} (id={account.id})")


async def main() -> None:
    users_fixture = await _load("users", "debug")
    accounts_fixture = await _load("accounts", "debug")

    print(f"Seeding {len(users_fixture)} users, {len(accounts_fixture)} accounts")
    async with _async_session_maker() as session:
        async with session.begin():
            users = await _seed_users(session, users_fixture)
            await _seed_accounts(session, accounts_fixture, users)
    print("Done.")


if __name__ == "__main__":
    with disabled_engine_echo():
        asyncio.run(main())
