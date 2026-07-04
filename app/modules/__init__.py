def init_modules():
    """
    Импортирует все модули с SQLAlchemy моделями, тем самым добавляя их в `Base.metadata`.
    Эта функция нужна исключительно для её вызова в `alembic/env.py` и `tests/conftest.py`
    """
    # TODO: заменить на автозагрузку, можно через pkgutil
    import app.modules.accounts.models
    import app.modules.auth
    import app.modules.users
