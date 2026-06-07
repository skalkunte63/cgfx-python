from typing import Callable, TypeVar, Any, get_args, get_type_hints
import annotationlib

from .core import Try

T = TypeVar('T')

def asType(type: type, value: T) -> T | None:
    return value if isinstance(value, type) else None

def getReturnType(func: Callable[..., Any], default: type|None = None) -> type:
    """
    Determines the return type of the function or property.
    """
    target = getattr(func, 'fget', func) # returns fget for a property OR func itself

    # Try evaluating hints. This might fail if types are not yet defined (forward references).
    # If evaluation fails (i.e., returns None), attempt to retrieve the raw annotation.
    # In Python 3.14+, annotations might be retrieved via __annotate__ function.
    # We try to get them via annotationlib if available, or fallback to __annotations__.
    return Try(lambda: get_type_hints(target).get('return')) \
        or Try(lambda: annotationlib.get_annotations(target, format=annotationlib.Format.FORWARDREF).get('return')) \
        or Try(lambda: getattr(target, '__annotations__', {}).get('return')) or default
