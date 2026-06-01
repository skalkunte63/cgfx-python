from typing import Any, TypeVar

T = TypeVar('T')

def asType(type: type, value: T) -> T | None:
    return value if isinstance(value, type) else None
