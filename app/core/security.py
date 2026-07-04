from datetime import datetime, timedelta, timezone
from typing import Any, Mapping
import uuid, asyncio

from pwdlib.hashers.argon2 import Argon2Hasher
from pwdlib import PasswordHash
import jwt

from app.core.config import settings

_pwd_context = PasswordHash([Argon2Hasher()])
_SECRET_KEY = settings.SECRET_KEY


### Passwords ###
# Sync-версии с суффиксом, а не async, чтобы никто случайно не использовал sync
# версию вместо async и не блокировал этим event-loop
async def hash_password(password: str) -> str:
    """Возвращает пароль в захешированном виде, готовом для проверки через verify_password."""
    return await asyncio.to_thread(hash_password_sync, password)

async def verify_password(plain_pass: str, hashed_pass: str) -> bool:
    """Проверяет соответствие переданного сырого пароля захешированному"""
    return await asyncio.to_thread(verify_password_sync, plain_pass, hashed_pass)

def hash_password_sync(password: str) -> str:
    """Аналогична `hash_password`, но синхронна. Например, для миграций, или из консоли."""
    return _pwd_context.hash(password)

def verify_password_sync(plain_pass: str, hashed_pass: str) -> bool:
    """Аналогична `verify_password`, но синхронна. Например, для миграций, или из консоли."""
    return _pwd_context.verify(plain_pass, hashed_pass)


### JWT tokens ###
_JWT_CLAIMS = frozenset(("exp", "nbf", "iat", "aud", "iss", "sub", "jti"))

# Используемые claims в проекте, нужны для удаления их из payload
_USED_JWT_CLAIMS = frozenset(("exp", "iat", "jti"))


# Эти функции общие для любых JWT токенов в проекте
# Всё специфичное для auth определено в modules.auth
def encode_jwt_token(payload: Mapping[str, Any], lifetime: timedelta) -> str:
    now = datetime.now(timezone.utc)
    data = {  # Ключи используются только для jwt.encode & jwt.decode, особенно exp
        "exp": now + lifetime,
        "iat": now,
        "jti": str(uuid.uuid4()),
    }
    assert data.keys() == _USED_JWT_CLAIMS

    for key in _JWT_CLAIMS:
        if key in payload:
            raise ValueError(
                f"Payload should not contain special JWT claims. Key: {key}"
            )

    data.update(payload)
    return jwt.encode(data, _SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def decode_jwt_token(token: str) -> dict[str, Any]:
    """
    Raises:
        jwt.ExpiredSignatureError: токен просрочился (наследник `jwt.InvalidTokenError`)
        jwt.InvalidTokenError: токен невалиден
    """
    payload = jwt.decode(
        token, _SECRET_KEY, algorithms=[settings.JWT_ALGORITHM]
    )

    for key in _USED_JWT_CLAIMS:
        payload.pop(key)

    return payload
