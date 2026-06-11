from typing import Callable, Any, get_type_hints
import annotationlib

from .core import Try

def asType[T](t: type, value: T) -> T | None:
    return value if isinstance(value, t) else None

def getReturnType(func: Callable[..., Any], default: type|None = None) -> type | None:
    """
    Determines the return type of the function or property.

        :param default: A type to return if func has inaccessible type info **(e.g., lambdas)**.
                        If `None` or `type(None)` is specified, the function will return None.

        :return: The return type of the function or property if available, `default` otherwise.`
    """
    target = getattr(func, 'fget', func) # returns fget for a property OR func itself

    # Try evaluating hints. This might fail if types are not yet defined (forward references).
    # If evaluation fails (i.e., returns None), attempt to retrieve the raw annotation.
    # In Python 3.14+, annotations might be retrieved via __annotate__ function.
    # We try to get them via annotationlib if available, or fallback to __annotations__.
    return Try(lambda: get_type_hints(target).get('return')) \
        or Try(lambda: annotationlib.get_annotations(target, format=annotationlib.Format.FORWARDREF).get('return')) \
        or Try(lambda: getattr(target, '__annotations__', {}).get('return')) \
        or (default if default is not type(None) else None)

def ProjectAs[T](v: Any, def_value: T | None) -> T | None:
    if v is None or def_value is None: return v
    typ= type(def_value)
    return asType(typ, v) or Try(typ, v, onErr=lambda _: def_value)

def default_of[T](t: type[T]) -> T:
    if t in (int, str, bool, float, list, dict, set, tuple): return t()
    if hasattr(t, '__default_of__'): return t.__default_of__()
    return None
