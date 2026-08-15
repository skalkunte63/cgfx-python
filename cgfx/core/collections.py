from typing import Callable, Iterator, Iterable, Any, TypeVar
import threading
from builtins import isinstance as istype

from .types import asType
from ..iterables import first
from ..core.generics import generictype

@generictype
class Map[TKey, V](dict[TKey, V]):
    """ A subclass of dict that optionally accepts a keyid function to change the identity for keys.

    This is implemented as a realized generic type, supported by generics module.
    """
    def __init__(m, *args, keyid: Callable[[TKey], Any] | None = None, **kwargs):
        super().__init__()
        m._id= keyid or (lambda x: x)
        m.update(*args, **kwargs)
        assert not istype(TKey, TypeVar), "TKey is not a concrete type -- possible issue with generics module"

    def __new__(cls, *args, **kwargs):
        if cls is Map:
            # Infer generic type arguments from supplied parameters
            match first(args):
                case tuple() as tup: cls= cls[type(tup[0]), type(tup[1])]
                case dict() as d: cls= cls[type(first(d.keys())), type(first(d.values()))]
                case _: cls= cls[object, object]

        return super().__new__(cls, *args, **kwargs)

    def __getitem__(m, key: TKey) -> V: return super().__getitem__(m._keyOf(key))
    def __setitem__(m, key: TKey, value: V): super().__setitem__(m._keyOf(key), value)
    def __delitem__(m, key: TKey): super().__delitem__(m._keyOf(key))
    def __contains__(m, key: object) -> bool: return super().__contains__(m._keyOf(key))
    def __iter__(m) -> Iterator[TKey]: iter(m.keys())
    def __reversed__(m) -> Iterator[TKey]: return map(lambda k: k.val, super().__reversed__())

    def get(m, key: TKey, default: V | None = None) -> V | None:
        return super().get(m._keyOf(key), default)

    def pop(m, key: TKey, default: V | None = None) -> V:
        return super().pop(m._keyOf(key), default)

    def popitem(m) -> tuple[TKey, V]:
        k, v= super().popitem()
        return k.val, v

    def setdefault(m, key: TKey, default: V | None = None) -> V:
        return super().setdefault(m._keyOf(key), default)

    def update(m, *args, **kwargs):
        # noinspection PyCallingNonCallable
        def parseKey(k: TKey | str) -> TKey: return asType[TKey](k) or TKey(k)
        super().update({*m._xform(args)})
        super().update((m._keyOf(parseKey(k)), v) for k,v in kwargs.items())

    def keys(m) -> Iterable[TKey]: return (k.val for k in [*super().keys()])

    def items(m) -> Iterable[tuple[TKey, V]]:
        return ((k.val,v) for k,v in super().items())

    @classmethod
    def fromkeys(cls, iterable: Iterable[TKey], value: V | None = None) -> 'Map[TKey, V]':
        if cls is Map:
            _K, _V= type(first(iterable) or object()), object if value is None else type(value)
            return cls[_K, _V].fromkeys(iterable, value)

        return cls((), **super().fromkeys(iterable, value))

    def _keyOf(m, key: TKey | str): return m._Key(key, m._id(key))

    def _xform(m, args):
        for arg in args:
            match arg:
                case tuple() as k,v if istype(k, TKey): yield m._keyOf(k), v
                case dict() as d: yield from ((m._keyOf(k), v) for k,v in d.items() if istype(k, TKey))

    class _Key:
        def __init__(m, key: TKey, keyid: Any): m.val= key; m.id= keyid
        def __eq__(m, other): return istype(other, type(m)) and m.id == other.id
        def __ne__(m, other): return not m.__eq__(other)
        def __hash__(m): return hash(m.id)



#TODO: This needs more attention for concurrency and to support Iterable
@generictype
class ConcurrentDict[K, V]:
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
            m.data: Map[K, V] = Map[K,V]() #{}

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
