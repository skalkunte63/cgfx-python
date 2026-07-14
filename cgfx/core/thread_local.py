import threading
from typing import Callable

from .generics import generictype
from .types import defaultOf


@generictype
class ThreadLocal[T]():
    """
    A container for thread-local values with support for default values.

    This class wraps `threading.local()` to provide a more convenient and type-safe way 
    to manage data that is unique to each thread.

    :param T: The type of the value stored in the thread-local storage.
    """
    def __init__(m, default: Callable[[], T | None] = None):
        """
        Initializes the ThreadLocal instance.

        :param default: A callable that returns a default value for the current thread 
                        if no value has been set yet. If None, it defaults to a 
                        callable returning None.
        """
        # TODO: the default factory should ideally return default(T), a 'zero' value for the type T
        m._default: Callable[[], T] = default or (lambda: defaultOf[T])
        m._local = threading.local()

    def swap(m, val: T) -> T | None:
        old, m.value = m.value, val
        return old

    @property
    def value(m) -> T: return getattr(m._local, 'value', m._default())

    @value.setter
    def value(m, v: T): m._local.value = v