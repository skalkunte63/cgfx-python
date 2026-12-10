import sys
import builtins
import atomics
import os
import ctypes
import ctypes.util
from pkgutil import resolve_name
from collections.abc import Callable, Iterable, Iterator
from atomics._impl.patomic import Patomic
from typing import Iterator
from builtins import isinstance as istype
from ctypes import _SimpleCData as CData, byref, c_void_p as IntPtr, py_object as pyObject, _Pointer

from . import Try, types, trace
from .generics import generic
from .types import defaultOf

fmt: Callable[...,str] # Placeholder symbol declaration for internal function

globals()["__builtins__"] = {
        **vars(builtins),
        "fmt": lambda *args, **kwargs: __builtins__.__setitem__("fmt", (fn := resolve_name("cgfx.strings:formatAsLine"))) or fn(*args, **kwargs),
    }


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

def _ensure_cached(width: int) -> int:
    assert 0 < width <= 16

    if _FP_LOAD[idx_u:= width << 1] is not None: return width

    ops = Patomic.ops(width)
    idx_s = idx_u + 1
    _FP_LOAD[idx_u] = _FP_LOAD[idx_s] = ops.fp_load
    _FP_XCHG[idx_u] = _FP_XCHG[idx_s] = ops.xchg_ops.fp_exchange
    _FP_CMPXCHG[idx_u] = _FP_CMPXCHG[idx_s] = ops.xchg_ops.fp_cmpxchg_strong
    _FP_INC[idx_u], _FP_DEC[idx_u] = ops.unsigned_ops.fp_fetch_inc, ops.unsigned_ops.fp_fetch_dec
    _FP_INC[idx_s], _FP_DEC[idx_s] = ops.signed_ops.fp_fetch_inc, ops.signed_ops.fp_fetch_dec
    return width

_SEQ_CST = atomics.MemoryOrder.SEQ_CST.value

# ctypes '_type_' codes of the simple integral types an Atomic can operate on through a pointer
_SUPPORTED, _SIGNED = "bBhHiIlLqQ?O", "bhilq"
_PO_TYPES = (pyObject, IntPtr)

class _ValueType:
    @staticmethod
    def idOf(o, t: type= IntPtr) -> IntPtr|int: return t(int(o or 0))

    @staticmethod
    def toObj(atom: CData): return atom.value

    @staticmethod
    def addRef(addr: IntPtr|int): return addr

    @staticmethod
    def decRef(addr: IntPtr|int): return addr


class _RefType:
    @staticmethod
    def idOf(o, t) -> IntPtr|int: return IntPtr(id(o))

    @staticmethod
    def toObj(atom: CData): return (pyObject.from_buffer(atom) if atom else atom).value

    @staticmethod
    def addRef(addr: IntPtr|int): _IncRef(addr); return addr

    @staticmethod
    def decRef(addr: IntPtr|int):
        try:
            _DecRef(addr); return addr
        except:
            return addr

def _toCData(obj: CData | ctypes._Pointer) -> CData:
    if istype(obj, CData):
        return IntPtr.from_buffer(obj) if istype(obj, _PO_TYPES) else obj

    if istype(obj, _Pointer): return _toCData(obj.contents)

    raise TypeError(f"Atomic functions must be called with ctypes simple types.")

def Exchange(slot: ctypes._Pointer | CData, toVal):
    value= _toCData(slot)

    idx = (ctypes.sizeof(value) << 1) + (value._type_ in _SIGNED)
    objType= _RefType if (value._type_ == "P") else _ValueType
    bufType= type(value)

    keep= objType.toObj(value) #keep old value alive until method exit
    toAddr, old = objType.addRef(objType.idOf(toVal, bufType)), objType.idOf(0, bufType)
    _FP_XCHG[idx](byref(value), byref(toAddr), _SEQ_CST, byref(old))

    oldVal = objType.toObj(old)
    objType.decRef(old)  # the slot's reference to the old value was transferred to us
    return oldVal

def CompareXchg(slot: ctypes._Pointer | CData, fromVal, toVal):
    value= _toCData(slot)

    idx = (ctypes.sizeof(value) << 1) + (value._type_ in _SIGNED)
    objType= _RefType if (value._type_ == "P") else _ValueType
    bufType= type(value)

    keep= objType.toObj(value)
    fromAddr, toAddr = objType.idOf(fromVal, bufType), objType.addRef(objType.idOf(toVal, bufType))
    ok = _FP_CMPXCHG[idx](byref(value), byref(fromAddr), byref(toAddr), _SEQ_CST, _SEQ_CST)

    res= fromVal if ok else objType.toObj(fromAddr)
    objType.decRef(fromAddr if ok else toAddr)  # toVal was not stored
    return res

def AtomicIncr(slot: ctypes._Pointer | CData):
    value= _toCData(slot)

    idx = (ctypes.sizeof(value) << 1) + (value._type_ in _SIGNED)
    objType= _RefType if (value._type_ == "P") else _ValueType
    if objType is _RefType: raise NotImplementedError()

    res = objType.idOf(0, type(value))
    _FP_INC[idx](byref(value), _SEQ_CST, byref(res))
    return objType.toObj(res) + 1

def AtomicDecr(slot: ctypes._Pointer | CData):
    value= _toCData(slot)

    idx = (ctypes.sizeof(value) << 1) + (value._type_ in _SIGNED)
    objType= _RefType if (value._type_ == "P") else _ValueType
    if objType is _RefType: raise NotImplementedError()

    res = objType.idOf(0, type(value))
    _FP_DEC[idx](byref(value), _SEQ_CST, byref(res))
    return objType.toObj(res) - 1

def AtomicRead(slot: ctypes._Pointer | CData):
    value= _toCData(slot)

    idx = (ctypes.sizeof(value) << 1) + (value._type_ in _SIGNED)
    objType= _RefType if (value._type_ == "P") else _ValueType

    res = objType.idOf(0, type(value))
    _FP_LOAD[idx](byref(value), _SEQ_CST, byref(res))
    return objType.toObj(res)

@generic
class Atomic[T]:
    """
    Atomic object wrapper for Python objects.

    Object references are held as raw addresses in a c_void_p slot that owns one reference
    to the object it points to; the reference counting is done explicitly by the Atomic.
    """

    __slots__ = ("_atom", )

    class owned(IntPtr):
        """A slot allocated by the Atomic itself; its reference is released when the Atomic is deleted."""
        def __init__(m, value: T | None = None):
            super().__init__(id(value))
            _RefType.addRef(m)

        def __del__(m): _RefType.decRef(m)

    def __new__(cls, value: T | None = None):
        if cls is not Atomic: return object.__new__(cls)
        tgtType= (cls._targetTypeOf(value) or type(value)) if value is not None else object
        return object.__new__(cls[tgtType])

    def __init__(m, value: T | None = None):
        if istype(value, ctypes._Pointer): value= m._targetOf(value);
        if T is int and istype(value,(int, type(None))): value= ctypes.c_longlong(value or 0)
        if T is bool and istype(value,(int, bool, type(None))): value= ctypes.c_bool(value or False)

        if istype(value, CData) and value._type_ not in _SUPPORTED:
            raise TypeError(f"Atomic does not support ctype {fmt(type(value))}; expected py_object or an integral type")

        # an existing py_object slot is reinterpreted in place as a raw address (from_buffer keeps its memory alive)
        if istype(value, pyObject): value= IntPtr.from_buffer(value)
        m._atom : CData = value if istype(value, CData) else Atomic.owned(value)

    @staticmethod
    def _targetTypeOf(ptr: ctypes._Pointer | T) -> type:
        if not istype(ptr, ctypes._Pointer) or not ptr: return None
        if (target := ptr._type_) is pyObject: target= Try(lambda: type(ptr.contents.value or object()))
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

    def inc(m) -> T | None:
        return AtomicIncr(m._atom)

    def dec(m) -> T | None:
        return AtomicDecr(m._atom)

    def swap(m, toVal: T | None) -> T | None:
        return Exchange(m._atom, toVal)

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        return CompareXchg(m._atom, fromVal, toVal)

    def __str__(m) -> str: return str(m.value)
    def __repr__(m) -> str: return repr(m.value)
    def __bool__(m): return bool(m.value)
    def __del__(m): m._atom = None  # Will release any owned object reference (see class owned above)
    def __call__(m) -> T: return AtomicRead(m._atom)


################################################################################
@generic
class AtomicArray[T]:
    """
    An array of Python objects allocated with machine word alignment.
    Uses platform-specific aligned allocation to ensure memory boundaries.
    """
    __slots__ = ("_base", "_len", "_data", "_elemSize")

    def __init__(m, size: int):
        m._len, m._base, m._data, m._elemSize = size, 0, None, ctypes.sizeof(pyObject)

        m._base = m._allocate(size * m._elemSize) #TODO: use native ctype for integeral python types
        m._data = (pyObject * size).from_address(m._base) # Create a ctypes array[py_object] view over the allocated memory

        assert ctypes.addressof(m._data) == m._base

        m.clear()

    def swapitem(m, index: int, value: T) -> T:
        return Exchange(m._ref(index), value)

    def changeitem(m, index: int, fromVal: T, toVal: T) -> T:
        return CompareXchg(m._ref(index), fromVal, toVal)

    def clear(m):
        default = defaultOf[T]()
        for i in range(m._len): m[i] = default

    def __getitem__(m, index: int) -> T:
        return AtomicRead(m._ref(index))

    def __setitem__(m, index: int, value: T):
        Exchange(m._ref(index), value)

    def __len__(m) -> int: return m._len

    def __iter__(m) -> Iterator[T]:
        base, step = m._base, m._elemSize
        for addr in range(base, base + m._len * step, step):
            yield AtomicRead(pyObject.from_address(addr))

    def __del__(m):
        if not m._base or sys.is_finalizing(): return

        # We must explicitly clear the objects in the array to decrement their refcounts
        # before we free the underlying memory.
        m.clear()
        del m._data

        m._free(m._base)

    @property
    def address(m) -> int:
        """The memory address of the first element in the array."""
        return m._base

    def __repr__(m) -> str: return f"{types.nameOf(type(m))}({m._len})"

    def _ref(m, index: int) -> pyObject:
        return pyObject.from_address(m._base + index * m._elemSize)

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

#Module initializer
[_ensure_cached(1<<x) for x in range(4)]
