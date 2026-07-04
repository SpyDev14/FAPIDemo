from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import relationship, Mapped, mapped_column
from sqlalchemy import BigInteger, DateTime, ForeignKey, func

from app.utils.orm.relationship_cascade import ALL_AND_DELETE_ORPHAN
from app.utils.orm.fk_on_delete import CASCADE
from app.modules.users import User
from app.core.database import Base
from app.core.types import Money

from .schemas import AccountRead, PaymentRead


class Account(Base):
    __tablename__ = "accounts"

    user_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete=CASCADE),
        index=True,
    )
    user: Mapped[User] = relationship(User, back_populates="accounts")
    # ID from external payment system
    external_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    # NOTE: без указания обычного default поле будет None до commit, поэтому везде нужно указывать оба
    balance: Mapped[Money] = mapped_column(
        server_default="0.00", default=Decimal("0.00")
    )

    payments: Mapped[list["Payment"]] = relationship(
        "Payment",
        back_populates="account",
        cascade=ALL_AND_DELETE_ORPHAN,
    )

    def as_read(self) -> "AccountRead":
        return AccountRead.model_validate(self, from_attributes=True)


class Payment(Base):
    __tablename__ = "payments"

    account_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey(Account.id, ondelete=CASCADE),
        index=True,
    )
    account: Mapped[Account] = relationship(Account, back_populates="payments")
    amount: Mapped[Money]
    transaction_id: Mapped[UUID] = mapped_column(unique=True)

    # Обычно мы будем сортировать эти записи в порядке "сначала новые",
    # но так как id увеличивается с каждой новой записью, сортировка
    # будет вестись не по created_at, а по уменьшению id, так как я не
    # хочу создавать лишний индекс (это не имеет смысла). Поэтому поле
    # используется только для хранения данных.
    # Для справки: индексы занимают много места на диске,
    # замедляют UPDATE & INSERT, взамен ускоряя все операции по полю
    # (такие как фильтрация, сортировка, JOIN-ы и так далее). Поэтому
    # каждый индекс должен быть оправдан и необходим, каждое поле по
    # которому мы часто производим операции должно быть индексировано.
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    def as_read(self) -> "PaymentRead":
        return PaymentRead.model_validate(self, from_attributes=True)
