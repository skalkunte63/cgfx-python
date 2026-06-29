from typing import Callable, Iterator
import threading

from ..core import generic_subclass


class ConcurrentDict[K, V](metaclass=generic_subclass):
    """
    A thread-safe dictionary implementation similar to .NET's ConcurrentDictionary.
    It provides atomic operations for adding, updating, and retrieving items.
    """
    __slots__ = ("_concurrencyLevel", "_segments", "__weakref__")

    def __init__(m, initialData: dict[K, V] | None = None, concurrencyLevel: int = 16):
        m._concurrencyLevel = concurrencyLevel
        m._segments = [m._Segment() for _ in range(concurrencyLevel)]
        if initialData:
            for k, v in initialData.items(): m[k] = v

    class _Segment:
        def __init__(m):
            m.lock = threading.RLock()
            m.data: dict[K, V] = {}

    def _getSegment(m, key: K) -> _Segment:
        return m._segments[hash(key) % m._concurrencyLevel]

    def __getitem__(m, key: K) -> V:
        return m._getSegment(key).data[key]

    def __setitem__(m, key: K, value: V):
        s = m._getSegment(key)
        with s.lock: s.data[key] = value

    def __delitem__(m, key: K):
        s = m._getSegment(key)
        with s.lock: del s.data[key]

    def __contains__(m, key: object) -> bool:
        return key in m._getSegment(key).data

    def __len__(m) -> int:
        return sum(len(s.data) for s in m._segments)

    def __iter__(m) -> Iterator[K]:
        keys = []
        for s in m._segments: keys.extend(s.data.keys())
        return iter(keys)

    def Get(m, key: K, default: V | None = None) -> V | None:
        return m._getSegment(key).data.get(key, default)

    def Clear(m):
        for s in m._segments:
            with s.lock: s.data.clear()

    def GetOrAdd(m, key: K, valueFactory: V | Callable[[K], V]) -> V:
        """
        Adds a key/value pair if the key does not already exist, 
        or returns the existing value if the key exists.
        """
        s = m._getSegment(key)
        with s.lock:
            if key in s.data: return s.data[key]
            value = valueFactory(key) if callable(valueFactory) else valueFactory
            s.data[key] = value
            return value

    def AddOrUpdate(m, key: K, addValue: V | Callable[[K], V], updateValueFactory: Callable[[K, V], V]) -> V:
        """
        Adds a key/value pair if the key does not already exist, 
        or updates a key/value pair if the key already exists.
        """
        s = m._getSegment(key)
        with s.lock:
            if key in s.data:
                newValue = updateValueFactory(key, s.data[key])
            else:
                newValue = addValue(key) if callable(addValue) else addValue
            s.data[key] = newValue
            return newValue

    def TryAdd(m, key: K, value: V) -> bool:
        """
        Attempts to add the specified key and value.
        Returns True if the key/value pair was added successfully; otherwise, False.
        """
        s = m._getSegment(key)
        with s.lock:
            if key in s.data: return False
            s.data[key] = value
            return True

    def TryUpdate(m, key: K, newValue: V, comparisonValue: V) -> bool:
        """
        Compares the existing value for the specified key with a specified value, 
        and if they are equal, updates the key with a third value.
        """
        s = m._getSegment(key)
        with s.lock:
            if key in s.data and s.data[key] == comparisonValue:
                s.data[key] = newValue
                return True
            return False

    def TryRemove(m, key: K) -> tuple[bool, V | None]:
        """
        Attempts to remove and return the value that has the specified key.
        Returns (True, value) if the object was removed successfully; otherwise, (False, None).
        """
        s = m._getSegment(key)
        with s.lock:
            if key in s.data: return True, s.data.pop(key)
            return False, None

    def ToDict(m) -> dict[K, V]:
        """Returns a snapshot of the dictionary as a standard dict."""
        res = {}
        for s in m._segments:
            with s.lock: res.update(s.data)
        return res

    def __repr__(m) -> str:
        return f"ConcurrentDict({repr(m.ToDict())})"
