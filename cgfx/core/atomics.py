import atomics
import ctypes
from ctypes import Structure
from typing import ContextManager

from .generics import generictype


@generictype
class Atomic[T]:
    """
    Atomic object wrapper for Python objects.

    Provides atomic operations for changing the referenced object.
    To minimize memory use, this is also a callable object returning the current value.
    This precludes the need to create a method object or a (lambda: atomic.value)
    """
    __slots__ = ("_atom",)

    class _intptr(Structure):
        _fields_ = [("_addr", ctypes.c_uint64)]
        def __init__(m, value: int = 0): super().__init__(); m._addr = value

    def __init__(m, value: T | None = None):
        m._atom = m._intptr(id(value))
        ctypes.pythonapi.Py_IncRef(ctypes.py_object(value))

    @property
    def value(m) -> T | None: return m()

    def swap(m, toVal: T | None) -> T | None:
        with m._view() as view:
            ctypes.pythonapi.Py_IncRef(ctypes.py_object(toVal))
            py = ctypes.cast(view.exchange(id(toVal)), ctypes.py_object)
            ctypes.pythonapi.Py_DecRef(py)
            return py.value

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        with m._view() as view:
            if not (res := view.cmpxchg_strong(id(fromVal), id(toVal))).success:
                return ctypes.cast(res.expected, ctypes.py_object).value

            assert ctypes.cast(res.expected, ctypes.py_object).value is fromVal

            ctypes.pythonapi.Py_IncRef(ctypes.py_object(toVal)) # keep alive while stored in _atom
            ctypes.pythonapi.Py_DecRef(ctypes.py_object(fromVal)) # release if no longer stored in _atom
            return fromVal

    def _view(m) -> ContextManager: return atomics.atomicview(m._atom, atomics.UINT)

    def __str__(m) -> str: return str(m.value)
    def __repr__(m) -> str: return repr(m.value)
    def __bool__(m): return bool(m.value)
    def __call__(m) -> T:
        with m._view() as view:
            return ctypes.cast(view.load(), ctypes.py_object).value
