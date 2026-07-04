from sqlalchemy.orm import InstrumentedAttribute
from sqlalchemy import Column


def _get_column(attr: InstrumentedAttribute) -> Column:
    col = attr.property.columns[0]
    if not isinstance(col, Column):
        raise RuntimeError(f"attr.property.columns[0] not a Column. Got: {type(col).__name__}")
    return col


def length_of(attr: InstrumentedAttribute) -> int:
    """
    Возвращает макс. длину строковой колонки SQLAlchemy.

    Examples:
        >>> length = length_of(User.email) # 255, например

    Raises:
        TypeError: переданная колонка не является строковой
        RuntimeError: attr.property.columns[0] вернул НЕ экземпляр Column
    """
    col = _get_column(attr)

    if not (length := getattr(col.type, "length", None)):
        raise TypeError(f"{attr.name} - не строковая колонка")
    return length
