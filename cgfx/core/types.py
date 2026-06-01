from typing import Any

def asType(type: type, value: Any) -> Any | None:
    return value if isinstance(value, type) else None
