import atomics
import ctypes
from .types import realizeGeneric


# TODO: Optimize when T is an integral type
# TODO: Realize subtypes to carry generic metadata similar to Lazy[T}
# TODO: Check for default Generic type info
class Atomic[T](ctypes.Structure):
    """
    Atomic object wrapper for Python objects.
    Provides atomic operations for changing the referenced object.
    """
    __slots__ = ("_obj",)
    _fields_ = [("_addr", ctypes.c_uint64)]
    __class_getitem__ = classmethod(realizeGeneric)

    def __init__(m, value: T | None = None):
        super().__init__(id(value))
        m._obj = value # Strong reference to object

    @property
    def value(m) -> T | None:
        return ctypes.cast(m._addr, ctypes.py_object).value if m._addr else None

    def swap(m, toVal: T | None) -> T | None:
        with atomics.atomicview(m, atomics.UINT) as view:
            oldAddr = view.exchange(id(toVal))
            m._obj = toVal
            return ctypes.cast(oldAddr, ctypes.py_object).value if oldAddr else None

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        fromAddr = id(fromVal)
        toAddr = id(toVal)
        with atomics.atomicview(m, atomics.UINT) as view:
            res = view.cmpxchg_strong(fromAddr, toAddr)
            if res.success: m._obj = toVal
            return ctypes.cast(res.expected, ctypes.py_object).value if res.expected else None

    def __str__(m) -> str: return str(m.value)
    def __repr__(m) -> str: return repr(m.value)
    def __bool__(m): return bool(m.value)
