from typing import Any, Annotated, Mapping
import hashlib, hmac, logging

from sqlalchemy.exc import IntegrityError
from sqlalchemy import select, update
from fastapi import Depends, status, HTTPException

from app.utils.orm.shortcuts import get_or_404, get_or_create, get_by_id_or_404
from app.modules.users import ExistsUser, User, UserService, UserServiceDep
from app.core.database import AsyncDBSession, AsyncDBSessionDep
from app.core.config import settings
from app.core.types import Money

from .schemas import PaymentWebhookData
from .models import Account, Payment

_logger = logging.getLogger(__name__)


class AccountService:
    def __init__(self, db: AsyncDBSession, user_s: UserService):
        self._db = db
        self._user_s = user_s

    @staticmethod
    def _compute_webhook_signature(fields: Mapping[str, Any], secret_key: str):
        """
        Params:
            fields: Поля, что используются для генерации сигнатуры со значениями.
        """
        # В сторонней системе подпись генерируется как SHA256 хеш строки,
        # полученной путём конкатенации строковых представлений всех значений,
        # отсортированных в алфавитном порядке по названию и с добавленным SECRET_KEY
        # на конце. Например, для словаря user_id, account_id,
        # transaction_id и amount строка для сигнатуры будет выглядеть как:
        # f"{account_id}{amount}{transaction_id}{user_id}{secret_key}"
        signature = (
            "".join(str(fields[k]) for k in sorted(fields.keys())) + secret_key
        )
        return hashlib.sha256(signature.encode()).hexdigest()

    def _verify_webhook_signature(self, data: PaymentWebhookData) -> bool:
        fields = data.model_dump(exclude={"signature"})
        expected_signature = self._compute_webhook_signature(
            fields, settings.SECRET_KEY
        )

        return hmac.compare_digest(expected_signature, data.signature)

    async def _get_or_create_account(
        self, external_id: int, user: ExistsUser
    ) -> tuple[Account, bool]:
        return await get_or_create(
            select(Account).where(Account.external_id == external_id),
            Account(user_id=user.id, external_id=external_id),
            self._db,
        )

    async def _change_account_balance(self, account_id: int, amount: Money):
        """
        Изменяет баланс по переданному id на переданную сумму.
        Сумма (`amount`) **может быть отрицательной**.
        """
        await self._db.execute(
            update(Account)
            .where(Account.id == account_id)
            .values(balance=Account.balance + amount)
        )

    async def try_process_payment(self, data: PaymentWebhookData) -> bool:
        """
        Возвращает `True`, если было обработано и `False`, если оплата **уже**
        была обработана.

        **ВАЖНО**: Делает ROLLBACK и начинает **новую** транзакцию (BEGIN).
        Сохраните свои изменения в БД **до** вызова этого метода (если необходимо).

        Raises:
            HTTPException: Пользователь не найден, 404 код
            HTTPException: Пользователь заблокирован, 400 код
            HTTPException: Сигнатура сфальсифицирована, 403 код
            HTTPException: Аккаунт не пренадлежит пользователю, 400 код
        """
        # Ниже нужна новая транзакция
        await self._db.rollback()

        if not self._verify_webhook_signature(data):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN, detail=f"Bad Signature"
            )

        user = await get_by_id_or_404(User, data.user_id, self._db)
        if not user.is_active:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"User by id {data.user_id} is blocked"
            )

        account, _ = await self._get_or_create_account(data.account_id, user)

        if not self.account_belong_to_user(account, user):
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                f"Account by id {account.id} not belong to user by id {user.id}",
            )

        # 1. Сохраняем потенциально созданный новый счёт
        # 2. Без commit/rollback нельзя начать новую транзакцию, что нужно ниже
        await self._db.commit()

        try:
            async with self._db.begin():
                self._db.add(
                    Payment(
                        transaction_id=data.transaction_id,
                        amount=data.amount,
                        account=account,
                    )
                )
                await self._change_account_balance(account.id, data.amount)
                return True
        except IntegrityError:
            # TODO: проверить что ошибка была вызвана именно нарушением unique transaction_id
            # будет вызвано при попытке создания дубликата т.к transaction_id должно
            # быть уникально, т.е это блок обработки повторного вызова.
            _logger.info(
                "Attempt to apply already applied payment. Attempt ignored."
            )
            return False

    async def get_user_accounts(self, user: ExistsUser) -> list[Account]:
        return list(
            await self._db.scalars(
                select(Account).where(Account.user_id == user.id)
            )
        )

    async def get_account_by_external_id_or_404(
        self, external_id: int, owner: ExistsUser
    ) -> Account:
        """
        Raises:
            HTTPException: Аккаунта с таким id и пользователем не существует, 404 код
        """
        account = await get_or_404(
            select(Account).where(
                Account.external_id == external_id, Account.user_id == owner.id
            ),
            f"Account with external_id {external_id} not found for user {owner.id}",
            self._db,
        )
        return account

    def account_belong_to_user(
        self, account: Account, owner: ExistsUser
    ) -> bool:
        return account.user_id == owner.id

    def _raise_if_account_not_belong_to_user(
        self, account: Account, owner: ExistsUser
    ):
        """
        Ожидается, что переданный account будет пренадлежать переданному пользователю
        В противном случае, это ошибка на уровне кода
        """
        if self.account_belong_to_user(account, owner):
            raise RuntimeError(
                f"Account by id {account.id} not belong to user by id {owner.id}"
            )

    # TODO: Добавить поддержку пагинации, кастомной сортировки и фильтрации
    async def get_account_payments(
        self, account: Account, owner: ExistsUser
    ) -> list[Payment]:
        """
        Возвращает все payment для переданного аккаунта с сортировкой от самых новых.

        Raises:
            RuntimeError: Аккаунт не принадлежит переданному пользователю
        """
        self._raise_if_account_not_belong_to_user(account, owner)
        stmt = (
            select(Payment)
            .where(Payment.account_id == account.id)
            .order_by(-Payment.id)
        )
        return list(await self._db.scalars(stmt))

    async def get_account_payment_or_404(
        self, payment_id: int, account: Account, owner: ExistsUser
    ) -> Payment:
        """
        Raises:
            HTTPException: Платёж с такими аккаунтом и id не найден, 404 код
            RuntimeError: Аккаунт не принадлежит переданному пользователю
        """
        self._raise_if_account_not_belong_to_user(account, owner)
        stmt = (
            select(Payment)
            .where(Payment.account_id == account.id, Payment.id == payment_id)
            .order_by(-Payment.id)
        )
        payment = await get_or_404(
            stmt,
            f"Payment with id {payment_id} not found for Account with id {account.id}",
            self._db,
        )
        return payment


def get_account_service(
    db: AsyncDBSessionDep, user_s: UserServiceDep
) -> AccountService:
    return AccountService(db=db, user_s=user_s)


AccountServiceDep = Annotated[AccountService, Depends(get_account_service)]
