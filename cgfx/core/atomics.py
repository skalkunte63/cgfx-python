import atomics
import ctypes
from typing import ContextManager
from builtins import isinstance as istype
from ctypes import _SimpleCData as CData

from . import Try
from .generics import generic


# ctypes '_type_' codes of the simple integral types an Atomic can operate on through a pointer
_signedCodes = "bhilq"
_supportedCodes = "bBhHiIlLqQ?O"

# Reference count primitives taking raw object addresses (PYFUNCTYPE keeps the GIL held; NULL is a no-op)
_IncRef = ctypes.PYFUNCTYPE(None, ctypes.c_void_p)(("Py_IncRef", ctypes.pythonapi))
_DecRef = ctypes.PYFUNCTYPE(None, ctypes.c_void_p)(("Py_DecRef", ctypes.pythonapi))

@generic
class Atomic[T]:
    """
    Atomic object wrapper for Python objects.

    Object references are held as raw addresses in a c_void_p slot that owns one reference
    to the object it points to; the reference counting is done explicitly by the Atomic.
    """
    __slots__ = ("_atom",)

    class _Ref(ctypes.c_void_p):
        """A slot holding the address of a Python object and owning one reference to it."""

    class owned(_Ref):
        """A slot allocated by the Atomic itself; its reference is released when the Atomic is deleted."""
        def __init__(m, value: T | None = None):
            _IncRef(id(value))
            super().__init__(id(value))

    def __new__(cls, value: T | None = None):
        if cls is not Atomic: return object.__new__(cls)
        tgtType= (cls._targetTypeOf(value) or type(value)) if value is not None else object
        return object.__new__(cls[tgtType])

    def __init__(m, value: T | None = None):
        if istype(value, ctypes._Pointer): value= m._targetOf(value);
        if T is int and istype(value,(int, type(None))): value= ctypes.c_size_t(value or 0)
        if T is bool and istype(value,(int, bool, type(None))): value= ctypes.c_bool(value or False)

        if istype(value, CData) and value._type_ not in _supportedCodes:
            raise TypeError(f"Atomic does not support type {type(value).__name__}; expected py_object or an integral type")

        # an existing py_object slot is reinterpreted in place as a raw address (from_buffer keeps its memory alive)
        if istype(value, ctypes.py_object): value= Atomic._Ref.from_buffer(value)
        m._atom : CData = value if istype(value, CData) else Atomic.owned(value)

    @staticmethod
    def _targetTypeOf(ptr: ctypes._Pointer | T) -> type:
        if not istype(ptr, ctypes._Pointer) or not ptr: return None
        if (target := ptr._type_) is ctypes.py_object: target= Try(lambda: type(ptr.contents.value or object()))
        return target or object

    @staticmethod
    def _targetOf(ptr: ctypes._Pointer) -> CData:
        """Returns a ctypes object sharing the memory referred to by ptr (it keeps ptr, and so its target, alive)."""
        if not ptr: raise ValueError("Atomic cannot refer to a NULL pointer")
        return ptr.contents

    @property
    def value(m) -> T | None: return m()

    @property
    def _holdsRef(m) -> bool: return istype(m._atom, Atomic._Ref)

    def _idOf(m, o) -> int: return id(o) if m._holdsRef else int(o or 0)

    def _toValue(m, addr: int) -> T:
        if not m._holdsRef: return type(m._atom)(addr).value
        return ctypes.cast(addr, ctypes.py_object).value if addr else None

    def inc(m) -> T | None:
        if m._holdsRef: raise NotImplementedError()
        with m._view() as view: return view.fetch_inc()+1

    def dec(m) -> T | None:
        if m._holdsRef: raise NotImplementedError()
        with m._view() as view: return view.fetch_dec()-1

    def swap(m, toVal: T | None) -> T | None:
        toAddr = m._idOf(toVal)
        if m._holdsRef: _IncRef(toAddr)  # the slot's reference must exist before the address is published

        with m._view() as view: oldAddr = view.exchange(toAddr)

        old = m._toValue(oldAddr)
        if m._holdsRef: _DecRef(oldAddr)  # the slot's reference to the old value was transferred to us
        return old

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        fromAddr, toAddr = m._idOf(fromVal), m._idOf(toVal)
        if m._holdsRef: _IncRef(toAddr)  # the slot's reference must exist before the address is published

        with m._view() as view: res = view.cmpxchg_strong(fromAddr, toAddr)

        if not m._holdsRef: return m._toValue(res.expected)
        if not res.success:
            _DecRef(toAddr)  # toVal was not stored
            return m._toValue(res.expected)

        _DecRef(fromAddr)  # the slot's reference to fromVal was transferred to us; the caller still holds fromVal
        return fromVal

    def _view(m) -> ContextManager:
        signed = atomics.INT if (m._atom._type_ in _signedCodes) else atomics.UINT
        return atomics.atomicview(m._atom, signed)

    def __lshift__(m, toVal: T | None) -> T | None: return m.swap(toVal)
    def __str__(m) -> str: return str(m.value)
    def __repr__(m) -> str: return repr(m.value)
    def __bool__(m): return bool(m.value)
    def __del__(m):
        # Only slots allocated by the Atomic own their reference; borrowed slots belong to their memory's owner
        if not istype(atom := getattr(m, "_atom", None), Atomic.owned): return
        addr, atom.value = atom.value, None
        _DecRef(addr)

    def __call__(m) -> T:
        return m.change(None, None)  #
