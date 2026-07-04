from contextlib import contextmanager
from typing import AsyncGenerator, TypeAlias, Annotated
from uuid import UUID

from sqlalchemy.ext.asyncio import (
    create_async_engine,
    async_sessionmaker,
    AsyncSession as _AsyncSession,
)
from sqlalchemy.orm import Mapped, mapped_column, DeclarativeBase
from sqlalchemy import BigInteger, UUID as SQL_UUID
from fastapi import Depends

from app.core.config import settings
from app.core.types import Money


class Base(DeclarativeBase):
    type_annotation_map = {
        UUID: SQL_UUID,
        Money: Money.SQLALCHEMY_TYPE,
    }
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)


# Если понядобятся где-то не нарушая архитектураы - сделаю публичными
# А пока только через get_db
_engine = create_async_engine(
    url=settings.asyncpg_db_url,
    echo=settings.DEBUG,
)

_async_session_maker = async_sessionmaker(_engine, expire_on_commit=False)
"""Разрешён импорт внутри scripts""" # scripts слабая причина сделать это публичным для всего проекта

AsyncDBSession: TypeAlias = _AsyncSession
"""Для импорта под аннотации"""


async def get_db() -> AsyncGenerator[AsyncDBSession, None]:
    async with _async_session_maker() as session:
        yield session


AsyncDBSessionDep = Annotated[AsyncDBSession, Depends(get_db)]


@contextmanager
def disabled_engine_echo():
    """
    Отключает эхо SQL запросов (если включено)

    Example:
    ```py
    with disabled_engine_echo():
        ...
    ```
    """
    original_echo = _engine.echo
    try:
        _engine.echo = False
        yield
    finally:
        _engine.echo = original_echo
