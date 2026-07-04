from sqlalchemy.exc import IntegrityError
from sqlalchemy import Select

from app.core.exceptions import Http404
from app.core.database import Base, AsyncDBSession


async def get_or_create[T: Base](
    stmt: Select[tuple[T]],
    new_instance: T,
    db: AsyncDBSession,
) -> tuple[T, bool]:
    """
    Пробует получить запись по переданному `stmt`, и если такой записи
    нет - добавляет в БД переданный `new_instance` и возвращает его же.

    **Не делает коммит.**

    Params:
        stmt:
            Select выражение, что должно вернуть 1 запись или None (напр.,
            `select(User).where(email = email)`). Будет обработано через
            `db.scalars(stmt).one_or_none()`.
        new_instance:
            Экземпляр, который будет добавлен в БД, если
            `db.scalars(stmt).one_or_none()` вернул null.

    Raises:
        MultipleResultsFound: stmt вернул несколько записей (поднимается методом
        `ScalarResult.one_or_none`)

    Returns:
        (instance, created)
    """
    async def get_exists() -> T | None:
        return (await db.scalars(stmt)).one_or_none()

    instance = await get_exists()

    if instance is not None:
        return (instance, False)

    try:
        async with db.begin_nested():
            db.add(new_instance)
            await db.flush()
            return (new_instance, True)
    # Поднимется при race condition добавлении (напр. нарушение уникальности)
    except IntegrityError:
        # savepoint (begin_nested) уже rollback
        instance = await get_exists()
        if instance is None:
            raise
        return (instance, False)


async def is_exists(stmt: Select, db: AsyncDBSession) -> bool:
    return (await db.execute(stmt.exists().select())).scalar() is True


async def get_or_404[T: Base](
    stmt: Select[tuple[T]], not_found_msg: str, db: AsyncDBSession
) -> T:
    """
    Return record or raise `HTTPException` with code 404 and given `not_found_msg` as detail.
    Raises:
        Http404: `stmt` вернул `None`, код 404.
        MultipleResultsFound: `stmt` вернул несколько записей (поднято методом `ScalarResult.one_or_none`)
    """
    obj = (await db.scalars(stmt)).one_or_none()
    if obj is None:
        raise Http404(not_found_msg)
    return obj


async def get_by_id_or_404[T: Base](
    model: type[T], id: int, db: AsyncDBSession
) -> T:
    """
    Возвращает запись по переданному id используя `db.get(model, id)` (используя
    сессионный кеш), или возбуждает исключение HTTPException с кодом 404 и detail
    вида: `User by id 5 does not exists`.

    Raises:
        Http404: запись не найдена (`db.get` вернул `None`).
    """
    obj = await db.get(model, id)
    if obj is None:
        raise Http404(f"{model.__name__} by id {id} does not exists")
    return obj
