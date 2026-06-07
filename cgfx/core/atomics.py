from typing import Generic, TypeVar
import atomics
import ctypes

T = TypeVar('T')

class AtomicObj(Generic[T]):
    """
    Atomic object wrapper for Python objects.
    Provides atomic operations for changing the referenced object.
    """
    def __init__(m, value: T | None = None):
        m._atomic = atomics.atomic(width=8, atype=atomics.UINT)
        m._atomic.store(id(value) if value is not None else 0)
        m._obj = value # Strong reference to object

    @property
    def value(m) -> T | None:
        addr = m._atomic.load()
        return ctypes.cast(addr, ctypes.py_object).value if addr else None

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        from_addr = id(fromVal) if fromVal is not None else 0
        to_addr = id(toVal) if toVal is not None else 0
        res = m._atomic.cmpxchg_strong(from_addr, to_addr)
        
        old_val = ctypes.cast(res.expected, ctypes.py_object).value if res.expected != 0 else None
        if res.success: m._obj = toVal
        return old_val

    def __str__(m) -> str: return str(m.value)
    def __repr__(m) -> str: return str(m.value)
