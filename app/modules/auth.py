from typing import Annotated
from enum import StrEnum

from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi import Depends, HTTPException, status
from sqlalchemy import select
from pydantic import BaseModel, ValidationError
from jwt import InvalidTokenError, ExpiredSignatureError

from app.modules.users import ExistsUser, User, UserService, UserServiceDep
from app.core.security import (
    decode_jwt_token,
    encode_jwt_token,
    verify_password,
)
from app.core.database import AsyncDBSession, AsyncDBSessionDep
from app.core.config import settings


### MARK: Schemas
class AuthTokens(BaseModel):
    access: str
    refresh: str


# Internal stuff
class _TokenType(StrEnum):
    REFRESH = "refresh"
    ACCESS = "access"


class _TokenPayload(BaseModel):
    user_id: int
    type: _TokenType


def _decode_auth_token(token: str) -> _TokenPayload:
    try:
        raw_payload = decode_jwt_token(token)
        return _TokenPayload.model_validate(raw_payload)
    except ExpiredSignatureError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED, "Auth token is expired"
        )
    except (InvalidTokenError, ValidationError):
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid auth token")


def _create_auth_tokens(user: ExistsUser) -> AuthTokens:
    refresh = _TokenPayload(user_id=user.id, type=_TokenType.REFRESH)
    access = _TokenPayload(user_id=user.id, type=_TokenType.ACCESS)

    return AuthTokens(
        refresh=encode_jwt_token(
            refresh.model_dump(), settings.JWT_REFRESH_TOKEN_LIFETIME
        ),
        access=encode_jwt_token(
            access.model_dump(), settings.JWT_ACCESS_TOKEN_LIFETIME
        ),
    )


### MARK: Services
class AuthService:
    """
    Отвечает за работу с аунтетификацией пользователя
    """

    def __init__(self, db: AsyncDBSession, user_s: UserService):
        self._db = db
        self._user_s = user_s

    async def login(self, email: str, password: str) -> AuthTokens:
        """
        Raises:
            HTTPException:
                - Неверен email или пароль, 401 код
                - Пользователь заблокирован, 403 код
        """
        user = await self._db.scalar(select(User).where(User.email == email))

        if user is None or not verify_password(password, user.hashed_password):
            raise HTTPException(
                # 401 стандарт для неверных данных (валидных, но не подходящих)
                status.HTTP_401_UNAUTHORIZED, "Wrong login or password"
            )

        # NOTE: Я думаю уместнее код 403, т.к тут даже будучи авторизованным
        # доступ будет запрещён
        # Код 403: "Пользователь авторизован, но у него нет прав"
        # Код 401: "Пользователь не авторизован (требуется аунтетификация)"
        # NOTE: Хотя возможно стоит позволить авторизоваться, но запретить
        # что-либо делать. Я думаю запретить и авторизовываться тоже стоит. Но в
        # любом случае этот момент не уточнялся.
        if not user.is_active:
            raise HTTPException(403, "You are blocked")

        return _create_auth_tokens(user)

    async def refresh_tokens(self, refresh_token: str) -> AuthTokens:
        """
        Raises:
            HTTPException:
                - Токен истёк или не валиден, 401 код
                - Это не Refresh токен, 400 код
                - Пользователь не найден, 404 код
                - Пользователь заблокирован, 403 код
        """
        payload = _decode_auth_token(refresh_token)
        if payload.type != _TokenType.REFRESH:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Awaited refresh token, got {payload.type}",
            )

        user = await self._user_s.get_active_user_by_id_or_404(payload.user_id)
        return _create_auth_tokens(user)


### MARK: Deps
def get_auth_service(
    db: AsyncDBSessionDep, user_s: UserServiceDep
) -> AuthService:
    return AuthService(db=db, user_s=user_s)


AuthServiceDep = Annotated[AuthService, Depends(get_auth_service)]


async def get_current_user(
    user_s: UserServiceDep,
    credentials: HTTPAuthorizationCredentials = Depends(HTTPBearer()),
) -> User:
    token = credentials.credentials
    payload = _decode_auth_token(token)

    if payload.type != _TokenType.ACCESS:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            f"Awaited access auth token, got {payload.type}",
        )

    return await user_s.get_active_user_by_id_or_404(payload.user_id)


CurrentUserDep = Annotated[User, Depends(get_current_user)]


async def get_current_admin(
    user: CurrentUserDep, user_s: UserServiceDep
) -> User:
    if not user_s.user_is_admin(user):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, "You don't have admin rights"
        )
    return user


CurrentAdminDep = Annotated[User, Depends(get_current_admin)]
