from typing import Annotated, TYPE_CHECKING
from enum import StrEnum

from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy import (
    String,
    Enum,
    true,
    text,
    update,
)
from pydantic import BaseModel, Field, EmailStr
from fastapi import Depends

from app.core.exceptions import Http404
from app.utils.orm.relationship_cascade import ALL_AND_DELETE_ORPHAN
from app.utils.orm.inspection import length_of
from app.utils.orm.shortcuts import get_by_id_or_404
from app.core.database import AsyncDBSession, Base, AsyncDBSessionDep
from app.core.security import hash_password

if TYPE_CHECKING:
    from app.modules.accounts.models import Account


### MARK: Models
class User(Base):
    __tablename__ = "users"

    class Role(StrEnum):
        """
        ВНИМАНИЕ: использование Role для проверки прав НЕ ДОПУСКАЕТСЯ.
        Для проверки прав используйте спец. методы / св-ва.
        """

        ADMIN = "admin"
        USER = "user"

    # Нужен индекст, т.к. часто ищем по почте, но unique уже добавляет индекс (UNIQUE INDEX)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    hashed_password: Mapped[str] = mapped_column(
        String(128)
    )  # С Argon2 будет 97 символов
    full_name: Mapped[str] = mapped_column(String(150))
    # маркер "пользователь не заблокирован"
    is_active: Mapped[bool] = mapped_column(server_default=true(), default=True)
    """Допускаеся прямая проверка активен ли пользователь по этому полю"""

    # enum вместо булевого флага "это админ" гибче для потенциальных расширений
    # и при этом почти ничего не стоит
    role: Mapped[Role] = mapped_column(
        Enum(Role), server_default=text("'USER'::role"), default=Role.USER
    )
    """
    ИСПОЛЬЗОВАНИЕ ДЛЯ ПРОВЕРОК ПРАВ ДОСТУПА ЗАПРЕЩЕНО

    Любые проверки должны осуществляться через методы или св-ва
    экземпляра / сервиса.
    """
    # Важно: relationship работает **только с list**. Sequence не поддерживается.
    accounts: Mapped[list["Account"]] = relationship(
        "Account", back_populates="user", cascade=ALL_AND_DELETE_ORPHAN
    )

    def as_read(self) -> "UserRead":
        return UserRead.model_validate(self, from_attributes=True)


### MARK: Types
# добавил, чтобы не передавать сырой user_id там, где пользователь точно должен существовать
type ExistsUser = User | UserRead

### MARK: Schemas
class UserRead(BaseModel):
    id: int
    email: EmailStr
    full_name: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(
        default=None, max_length=length_of(User.full_name)
    )
    is_active: bool | None = Field(default=None)


class UserCreate(BaseModel):
    email: EmailStr = Field(max_length=length_of(User.email))
    full_name: str = Field(max_length=length_of(User.full_name))
    # Максимальная длина указана для предотвращения DoS атаки (хотя без
    # публичного эндпоинта на регистрацию не актуально)
    password: str = Field(min_length=8, max_length=32)

### MARK: Services
class UserService:
    def __init__(self, db: AsyncDBSession):
        self._db = db

    async def get_active_user_by_id_or_404(self, user_id: int) -> User:
        """
        Raises:
            Http404: Пользователь с таким id не найден, код 404
            Http404: Пользователь заблокирован
        """
        user = await get_by_id_or_404(User, user_id, self._db)
        if not user.is_active:
            raise Http404(f"User by id {user.id} is inactive")
        return user

    async def create_user(self, data: UserCreate) -> User:
        """Создаёт пользователя, делает коммит"""
        user = User(
            hashed_password=await hash_password(data.password),
            **data.model_dump(exclude={"password"}),
        )
        self._db.add(user)
        await self._db.commit()
        await self._db.refresh(user)

        return user

    async def deactivate_user(self, user: ExistsUser):
        """
        Делает пользователя "не активным", т.е заблокированным.
        """
        await self._db.execute(
            update(User).where(User.id == user.id).values(is_active=False)
        )
        await self._db.commit()

    # Если роли будут переделаны под БД - придётся везде добавлять await
    def user_is_admin(self, user: User) -> bool:
        return user.role == User.Role.ADMIN


### MARK: Deps
def get_user_service(db: AsyncDBSessionDep) -> UserService:
    return UserService(db=db)


UserServiceDep = Annotated[UserService, Depends(get_user_service)]
