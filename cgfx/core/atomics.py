import atomics
from atomics._impl.patomic import Patomic
import ctypes
import ctypes.util
import os
from typing import ContextManager, Iterator
from builtins import isinstance as istype
from ctypes import _SimpleCData as CData

from . import Try, types, trace
from .generics import generic


# ctypes '_type_' codes of the simple integral types an Atomic can operate on through a pointer
_signedCodes = "bhilq"
_supportedCodes = "bBhHiIlLqQ?O"

# Reference count primitives taking raw object addresses (PYFUNCTYPE keeps the GIL held; NULL is a no-op)
_IncRef = ctypes.PYFUNCTYPE(None, ctypes.c_void_p)(("Py_IncRef", ctypes.pythonapi))
_DecRef = ctypes.PYFUNCTYPE(None, ctypes.c_void_p)(("Py_DecRef", ctypes.pythonapi))

_FP_LOAD    = [None] * 17
_FP_XCHG    = [None] * 17
_FP_CMPXCHG = [None] * 17
_FP_INC_S   = [None] * 17
_FP_DEC_S   = [None] * 17
_FP_INC_U   = [None] * 17
_FP_DEC_U   = [None] * 17

def _ensure_cached(w: int):
    if w <= 0 or w > 16 or _FP_LOAD[w] is not None: return
    ops = Patomic.ops(w)
    _FP_LOAD[w] = ops.fp_load
    _FP_XCHG[w] = ops.xchg_ops.fp_exchange
    _FP_CMPXCHG[w] = ops.xchg_ops.fp_cmpxchg_strong
    _FP_INC_S[w], _FP_DEC_S[w] = ops.signed_ops.fp_fetch_inc, ops.signed_ops.fp_fetch_dec
    _FP_INC_U[w], _FP_DEC_U[w] = ops.unsigned_ops.fp_fetch_inc, ops.unsigned_ops.fp_fetch_dec

_SEQ_CST = atomics.MemoryOrder.SEQ_CST.value

@generic
class Atomic[T]:
    """
    Atomic object wrapper for Python objects.

    Object references are held as raw addresses in a c_void_p slot that owns one reference
    to the object it points to; the reference counting is done explicitly by the Atomic.
    """
    __slots__ = ("_atom", "_addr", "_fp_xchg", "_fp_cmpxchg", "_fp_inc", "_fp_dec", "_fp_load", "_holds_ref", "_owned", "_buf_type")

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

        m._owned = istype(m._atom, Atomic.owned)
        m._holds_ref = m._atom._type_ in "OP"
        m._addr = ctypes.addressof(m._atom)

        width = ctypes.sizeof(m._atom)
        _ensure_cached(width)

        m._fp_load = _FP_LOAD[width]
        m._fp_xchg = _FP_XCHG[width]
        m._fp_cmpxchg = _FP_CMPXCHG[width]
        m._buf_type = ctypes.c_void_p if m._holds_ref else type(m._atom)

        if not m._holds_ref:
            if m._atom._type_ in _signedCodes:
                m._fp_inc, m._fp_dec = _FP_INC_S[width], _FP_DEC_S[width]
            else:
                m._fp_inc, m._fp_dec = _FP_INC_U[width], _FP_DEC_U[width]
        else:
            m._fp_inc = m._fp_dec = None

        trace << f"[Warn ] {types.nameOf(type(m))}: buf_type: {m._buf_type}"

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

    @property
    def _holdsRef(m) -> bool: return m._holds_ref

    def _idOf(m, o) -> int: return id(o) if m._holdsRef else int(o or 0)

    def _toValue(m, addr: int) -> T:
        if not m._holdsRef: return type(m._atom)(addr).value
        return ctypes.cast(addr, ctypes.py_object).value if addr else None

    def inc(m) -> T | None:
        if m._fp_inc is None: raise NotImplementedError()
        res = m._buf_type()
        m._fp_inc(m._addr, _SEQ_CST, ctypes.byref(res))
        return res.value + 1

    def dec(m) -> T | None:
        if m._fp_dec is None: raise NotImplementedError()
        res = m._buf_type()
        m._fp_dec(m._addr, _SEQ_CST, ctypes.byref(res))
        return res.value - 1

    def swap(m, toVal: T | None) -> T | None:
        toAddr = m._idOf(toVal)
        if m._holdsRef: _IncRef(toAddr)  # the slot's reference must exist before the address is published

        desired, old = m._buf_type(toAddr), m._buf_type()
        m._fp_xchg(m._addr, ctypes.byref(desired), _SEQ_CST, ctypes.byref(old))

        oldVal = m._toValue(old.value)
        if m._holdsRef: _DecRef(old.value)  # the slot's reference to the old value was transferred to us
        return oldVal

    def change(m, fromVal: T | None, toVal: T | None) -> T | None:
        fromAddr, toAddr = m._idOf(fromVal), m._idOf(toVal)
        if m._holdsRef: _IncRef(toAddr)  # the slot's reference must exist before the address is published

        expected, desired = m._buf_type(fromAddr), m._buf_type(toAddr)
        ok = m._fp_cmpxchg(m._addr, ctypes.byref(expected), ctypes.byref(desired), _SEQ_CST, _SEQ_CST)

        if not m._holdsRef: return m._toValue(expected.value)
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
        # Only slots allocated by the Atomic own their reference; borrowed slots belong to their memory's owner
        if not getattr(m, "_owned", False): return
        atom = m._atom
        addr, atom.value = atom.value, None
        _DecRef(addr)

    def __call__(m) -> T:
        res = m._buf_type()
        m._fp_load(m._addr, _SEQ_CST, ctypes.byref(res))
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

        m._ptr = m._allocate(size * ctypes.sizeof(ctypes.c_void_p))
        m._data = (ctypes.py_object * size).from_address(m._ptr) # Create a ctypes array[py_object] view over the allocated memory

        m.clear()

    def swapitem(m, index: int, value: T) -> T:
        return m._atomicref(index).swap(value)

    def changeitem(m, index: int, fromVal: T, toVal: T) -> T:
        return m._atomicref(index).change(fromVal, toVal)

    def clear(m):
        default = types.defaultOf[T]()
        for i in range(m._size): m[i] = default

    def __getitem__(m, index: int) -> T: return m._atomicref(index)()
    def __setitem__(m, index: int, value: T): m._atomicref(index).value= value

    def __len__(m) -> int: return m._size

    def __iter__(m) -> Iterator[T]:
        for i in range(m._size):
            yield m[i]

    def __del__(m):
        # We must explicitly clear the objects in the array to decrement their refcounts
        # before we free the underlying memory.
        if not m._ptr: return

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
        alignment = ctypes.sizeof(ctypes.c_void_p)
        if os.name == 'nt':
            # Windows: _aligned_malloc
            ucrtbase = ctypes.windll.ucrtbase
            _malloc = ucrtbase._aligned_malloc
            _malloc.restype = ctypes.c_void_p
            _malloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
            ptr = _malloc(size, alignment)
            if not ptr:
                raise MemoryError(f"Failed to allocate {size} bytes with {alignment} alignment")
            ctypes.memset(ptr, 0, size)
            return ptr
        else:
            # POSIX: posix_memalign
            libc_name = ctypes.util.find_library("c")
            libc = ctypes.CDLL(libc_name)
            ptr = ctypes.c_void_p()
            res = libc.posix_memalign(ctypes.byref(ptr), alignment, size)
            if res != 0:
                raise MemoryError(f"posix_memalign failed with error {res}")
            ctypes.memset(ptr.value, 0, size)
            return ptr.value

    @staticmethod
    def _free(ptr: int):
        if not ptr:
            return
        if os.name == 'nt':
            # Windows: _aligned_free
            ucrtbase = ctypes.windll.ucrtbase
            _afree = ucrtbase._aligned_free
            _afree.argtypes = [ctypes.c_void_p]
            _afree(ptr)
        else:
            # POSIX: free
            libc_name = ctypes.util.find_library("c")
            libc = ctypes.CDLL(libc_name)
            libc.free(ctypes.c_void_p(ptr))

