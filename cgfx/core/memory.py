import ctypes
import os
from typing import Generic, TypeVar, Iterator
from .generics import generic
from .atomics import Atomic
from . import types

#T = TypeVar("T")

@generic
class AlignedArray[T]:
    """
    An array of Python objects allocated with machine word alignment (or custom alignment).
    Uses platform-specific aligned allocation to ensure memory boundaries.
    """
    __slots__ = ("_ptr", "_size", "_alignment", "_data")

    def __init__(m, size: int, alignment: int | None = None):
        import ctypes
        word_size = ctypes.sizeof(ctypes.c_void_p)
        m._alignment = alignment or word_size
        m._size = size
        m._ptr = m._allocate(size * word_size, m._alignment)
        
        # Zero-initialize the memory to ensure all py_object pointers are NULL (0)
        ctypes.memset(m._ptr, 0, size * word_size)

        # Create a ctypes array view over the allocated memory
        ArrayType = ctypes.py_object * size
        m._data = ArrayType.from_address(m._ptr)
        
        # Initialize with default value.
        # We use Atomic[T].swap to correctly increment the refcount of the default value
        # as it moves into the array.
        default = types.defaultOf[T]()
        for i in range(size):
            m._atomicref(i).swap(default)

    def _allocate(self, size: int, alignment: int) -> int:
        import ctypes
        if os.name == 'nt':
            # Windows: _aligned_malloc
            ucrtbase = ctypes.windll.ucrtbase
            _malloc = ucrtbase._aligned_malloc
            _malloc.restype = ctypes.c_void_p
            _malloc.argtypes = [ctypes.c_size_t, ctypes.c_size_t]
            ptr = _malloc(size, alignment)
            if not ptr:
                raise MemoryError(f"Failed to allocate {size} bytes with {alignment} alignment")
            return ptr
        else:
            # POSIX: posix_memalign
            import ctypes.util
            libc_name = ctypes.util.find_library("c")
            libc = ctypes.CDLL(libc_name)
            ptr = ctypes.c_void_p()
            res = libc.posix_memalign(ctypes.byref(ptr), alignment, size)
            if res != 0:
                raise MemoryError(f"posix_memalign failed with error {res}")
            return ptr.value

    def _free(self, ptr: int):
        if not ptr:
            return
        import ctypes
        # Clear data view to avoid any access to freed memory
        if hasattr(self, '_data'):
            del self._data
        if os.name == 'nt':
            # Windows: _aligned_free
            ucrtbase = ctypes.windll.ucrtbase
            _afree = ucrtbase._aligned_free
            _afree.argtypes = [ctypes.c_void_p]
            _afree(ptr)
        else:
            # POSIX: free
            import ctypes.util
            libc_name = ctypes.util.find_library("c")
            libc = ctypes.CDLL(libc_name)
            libc.free(ctypes.c_void_p(ptr))

    def _ref(self, index: int) -> ctypes._Pointer[T]:
        return ctypes.cast(self._ptr + index * ctypes.sizeof(ctypes.py_object), ctypes.POINTER(ctypes.py_object))

    def _atomicref(self, index: int) -> Atomic[T]:
        if not 0 <= index < self._size:
            raise IndexError(f"Array index {index} out of range [0, {self._size})")

        ptr= ctypes.cast(self._ptr + index * ctypes.sizeof(ctypes.py_object), ctypes.POINTER(ctypes.py_object))
        return Atomic[T](ptr)

    def __getitem__(self, index: int) -> T:
        return self._atomicref(index)()

    def __setitem__(self, index: int, value: T):
        # Use Atomic.swap to perform the assignment atomically
        self._atomicref(index).swap(value)

    def swapitem(self, index: int, value: T) -> T:
        return self._atomicref(index).swap(value)

    def __len__(self) -> int:
        return self._size

    def __iter__(self) -> Iterator[T]:
        for i in range(self._size):
            yield self[i]

    def __del__(m):
        # We must explicitly clear the objects in the array to decrement their refcounts
        # before we free the underlying memory.
        if hasattr(m, '_ptr') and m._ptr:
            # We use the _data view for clearing as it's safer during __del__
            # than creating new Atomic objects.
            if hasattr(m, '_data'):
                default = types.defaultOf[T]()
                for i in range(m._size): m[i] = default

            ptr_to_free, m._ptr = m._ptr, 0
            m._free(ptr_to_free)

    @property
    def address(self) -> int:
        """The memory address of the first element in the array."""
        return self._ptr

    @property
    def alignment(self) -> int:
        """The alignment of the array in bytes."""
        return self._alignment

    def __repr__(self) -> str:
        return f"AlignedArray[{self._size}](alignment={self._alignment})"
