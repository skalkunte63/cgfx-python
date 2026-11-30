import sys

import atomics
import threading
from atomics._impl.patomic import Patomic
import ctypes
import ctypes.util
import os
from typing import Iterator
from builtins import isinstance as istype
from ctypes import _SimpleCData as CData, byref, c_void_p as IntPtr

from . import Try, types, trace
from .generics import generic


# Reference count primitives taking raw object addresses (PYFUNCTYPE keeps the GIL held; NULL is a no-op)
_IncRef      = ctypes.PYFUNCTYPE(None, IntPtr)(("Py_IncRef", ctypes.pythonapi))
_DecRef      = ctypes.PYFUNCTYPE(None, IntPtr)(("Py_DecRef", ctypes.pythonapi))

_OpFunc      = ctypes.CFUNCTYPE(None, IntPtr, ctypes.c_int, IntPtr)
_XchgFunc    = ctypes.CFUNCTYPE(None, IntPtr, IntPtr, ctypes.c_int, IntPtr)
_CmpXchgFunc = ctypes.CFUNCTYPE(ctypes.c_int, IntPtr, IntPtr, IntPtr, ctypes.c_int, ctypes.c_int)

_FP_LOAD    : list[_OpFunc]      = [None] * 34
_FP_XCHG    : list[_XchgFunc]    = [None] * 34
_FP_CMPXCHG : list[_CmpXchgFunc] = [None] * 34
_FP_INC     : list[_OpFunc]      = [None] * 34
_FP_DEC     : list[_OpFunc]      = [None] * 34

def _ensure_cached(w: int) -> int:
    assert 0 < w <= 16

    if _FP_LOAD[idx_u:= w << 1] is not None: return w

    ops = Patomic.ops(w)
    idx_s = idx_u + 1
    _FP_LOAD[idx_u] = _FP_LOAD[idx_s] = ops.fp_load
    _FP_XCHG[idx_u] = _FP_XCHG[idx_s] = ops.xchg_ops.fp_exchange
    _FP_CMPXCHG[idx_u] = _FP_CMPXCHG[idx_s] = ops.xchg_ops.fp_cmpxchg_strong
    _FP_INC[idx_u], _FP_DEC[idx_u] = ops.unsigned_ops.fp_fetch_inc, ops.unsigned_ops.fp_fetch_dec
    _FP_INC[idx_s], _FP_DEC[idx_s] = ops.signed_ops.fp_fetch_inc, ops.signed_ops.fp_fetch_dec
    return w

_SEQ_CST = atomics.MemoryOrder.SEQ_CST.value

@generic
class Atomic[T]:
    """
    Atomic object wrapper for Python objects.

    Object references are held as raw addresses in a c_void_p slot that owns one reference
    to the object it points to; the reference counting is done explicitly by the Atomic.
    """

    __slots__ = ("_atom", "_addr", "_idx", "_refStatus", "_buf_type")

    class owned(IntPtr):
        """A slot allocated by the Atomic itself; its reference is released when the Atomic is deleted."""
        def __init__(m, value: T | None = None):
            _IncRef(id(value))
            super().__init__(id(value))

    def __new__(cls, value: T | None = None):
        if cls is not Atomic: return object.__new__(cls)
        tgtType= (cls._targetTypeOf(value) or type(value)) if value is not None else object
        return object.__new__(cls[tgtType])

    def __init__(m, value: T | None = None):
        m._refStatus = 0

        if istype(value, ctypes._Pointer): value= m._targetOf(value);
        if T is int and istype(value,(int, type(None))): value= ctypes.c_longlong(value or 0)
        if T is bool and istype(value,(int, bool, type(None))): value= ctypes.c_bool(value or False)

        # ctypes '_type_' codes of the simple integral types an Atomic can operate on through a pointer
        supportedCodes, signedCodes = "bBhHiIlLqQ?O", "bhilq"

        if istype(value, CData) and value._type_ not in supportedCodes:
            raise TypeError(f"Atomic does not support type {type(value).__name__}; expected py_object or an integral type")

        # an existing py_object slot is reinterpreted in place as a raw address (from_buffer keeps its memory alive)
        if istype(value, ctypes.py_object): value= IntPtr.from_buffer(value)
        m._atom : CData = value if istype(value, CData) else Atomic.owned(value)

        width = _ensure_cached(ctypes.sizeof(m._atom))

        m._refStatus = (m._atom._type_ == "P") | -istype(m._atom, Atomic.owned)
        m._addr = ctypes.addressof(m._atom)
        m._idx = (width << 1) + (m._atom._type_ in signedCodes)
        m._buf_type = IntPtr if m._refStatus else type(m._atom)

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

    @value.setter
    def value(m, value: T | None): m.swap(value)

    def _idOf(m, o) -> int: return id(o) if m._refStatus else int(o or 0)

    def _toValue(m, addr: int) -> T:
        if not m._refStatus: return type(m._atom)(addr).value
        return ctypes.cast(addr, ctypes.py_object).value if addr else None

    #TODO: Support this when this object represents a pointer to a type
    def inc(m) -> T | None:
        if m._refStatus: raise NotImplementedError()
        res = m._buf_type()
        _FP_INC[m._idx](m._addr, _SEQ_CST, byref(res))
        return res.value + 1

    #TODO: Support this when this object represents a pointer to a type
    def dec(m) -> T | None:
        if m._refStatus: raise NotImplementedError()
        res = m._buf_type()
        _FP_DEC[m._idx](m._addr, _SEQ_CST, byref(res))
        return res.value - 1

    def swap(m, toVal: T | None) -> T | None:
        toAddr = m._idOf(toVal)
        if m._refStatus:
            keep = m()  # TODO: Need a way to defer releasing after current value is changed
            _IncRef(toAddr)  # the slot's reference must exist before the address is published

        desired, old = m._buf_type(toAddr), m._buf_type()
        _FP_XCHG[m._idx](m._addr, byref(desired), _SEQ_CST, byref(old))

        oldVal = m._toValue(old.value)
        if m._refStatus: _DecRef(old.value)  # the slot's reference to the old value was transferred to us
        return oldVal

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        fromAddr, toAddr = m._idOf(fromVal), m._idOf(toVal)
        if m._refStatus:
            keep = m()  # TODO: Need a way to defer releasing after current value is changed
            _IncRef(toAddr)  # the slot's reference must exist before the address is published

        expected, desired = m._buf_type(fromAddr), m._buf_type(toAddr)
        ok = _FP_CMPXCHG[m._idx](m._addr, byref(expected), byref(desired), _SEQ_CST, _SEQ_CST)

        if not m._refStatus: return m._toValue(expected.value)
        if not ok:
            _DecRef(toAddr)  # toVal was not stored
            return m._toValue(expected.value)

        _DecRef(fromAddr)  # the slot's reference to fromVal was transferred to us; the caller still holds fromVal
        return fromVal

    def __lshift__(m, toVal: T | None) -> T | None: return m.swap(toVal)
    def __str__(m) -> str: return str(m.value)
    def __repr__(m) -> str: return repr(m.value)
    def __bool__(m): return bool(m.value)
    def __del__(m):
        keep = m()  # TODO: Need a way to defer releasing after current value is changed
        try:
            # If this object owns its reference (refStatus would be -1), then release it
            if m._refStatus < 0: _DecRef(m._atom.value)
        except: pass

    def __call__(m) -> T:
        res = m._buf_type()
        _FP_LOAD[m._idx](m._addr, _SEQ_CST, byref(res))
        return m._toValue(res.value)


################################################################################
@generic
class AtomicArray[T]:
    """
    An array of Python objects allocated with machine word alignment.
    Uses platform-specific aligned allocation to ensure memory boundaries.
    """
    __slots__ = ("_ptr", "_size", "_data")

    def __init__(m, size: int):
        m._size, m._ptr, m._data = size, 0, None

        m._ptr = m._allocate(size * ctypes.sizeof(IntPtr))
        m._data = (ctypes.py_object * size).from_address(m._ptr) # Create a ctypes array[py_object] view over the allocated memory

        m.clear()

    def swapitem(m, index: int, value: T) -> T:
        return m._atomicref(index).swap(value)

    def changeitem(m, index: int, fromVal: T, toVal: T) -> T:
        return m._atomicref(index).change(fromVal, toVal)

    def clear(m):
        default = types.defaultOf[T]()
        for i in range(m._size): m[i] = default

    def __getitem__(m, index: int) -> T: return m._atomicref(index)() # m._data[index] would be faster but unsafe
    def __setitem__(m, index: int, value: T): m._atomicref(index).value= value

    def __len__(m) -> int: return m._size

    def __iter__(m) -> Iterator[T]:
        for i in range(m._size):
            yield m[i]

    def __del__(m):
        # We must explicitly clear the objects in the array to decrement their refcounts
        # before we free the underlying memory.
        if not m._ptr or sys.is_finalizing(): return

        m.clear()
        del m._data

        m._free(m._ptr)

    @property
    def address(m) -> int:
        """The memory address of the first element in the array."""
        return m._ptr

    def __repr__(m) -> str: return f"{types.nameOf(type(m))}({m._size})"

    def _atomicref(m, index: int) -> Atomic[T]:
        if not 0 <= index < m._size:
            raise IndexError(f"Array index {index} out of range [0, {m._size})")

        ptr= ctypes.cast(m._ptr + index * ctypes.sizeof(ctypes.py_object), ctypes.POINTER(ctypes.py_object))
        return Atomic[T](ptr)

    @staticmethod
    def _allocate(size: int) -> int:
        alignment = ctypes.sizeof(IntPtr)
        if os.name == 'nt':  # Windows: _aligned_malloc
            _malloc = ctypes.CFUNCTYPE(IntPtr, ctypes.c_size_t, ctypes.c_size_t)(("_aligned_malloc", ctypes.windll.ucrtbase))
            ptr:int = _malloc(size, alignment)
            if not ptr: raise MemoryError(f"Failed to allocate {size} bytes with {alignment} alignment")
        else:  # POSIX: posix_memalign
            libc = ctypes.CDLL(ctypes.util.find_library("c"))
            voidp = IntPtr()
            errNo = libc.posix_memalign(ctypes.byref(voidp), alignment, size)
            if errNo != 0: raise MemoryError(f"posix_memalign failed with error {errNo}")
            ptr= voidp.value

        ctypes.memset(ptr, 0, size)
        return ptr

    @staticmethod
    def _free(ptr: int):
        if not ptr: return
        if os.name == 'nt':
            _free = ctypes.CFUNCTYPE(None, IntPtr)(("_aligned_free", ctypes.windll.ucrtbase))
            _free(ptr)
        else:
            # POSIX: free
            libc = ctypes.CDLL(ctypes.util.find_library("c"))
            libc.free(IntPtr(ptr))

