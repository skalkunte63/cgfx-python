import itertools
from collections import namedtuple
from collections.abc import Mapping, KeysView, ValuesView, Iterable, Iterator
from typing import Callable, Any, TypeVar
from inspect import isroutine
from builtins import isinstance as istype

from .types import asType, nameOf
from ..iterables import first
from ..core.generics import generic
from .atomics import Atomic, AtomicArray

import builtins
from pkgutil import resolve_name

# Internal symbols that are not accessible/visible outside this module
NILType= namedtuple('NILType', 'name') # Parameter default used to recognize unspecified arguments
fmt: Callable[...,str] # Placeholder symbol declaration for internal function
NIL: NILType # Symbol used to represent an unspecified argument, or as a private sentinel
TOMBSTONE: tuple

globals()["__builtins__"] = {
        **vars(builtins),
        "fmt": lambda *args, **kwargs: __builtins__.__setitem__("fmt", (fn := resolve_name("cgfx.strings:formatAsLine"))) or fn(*args, **kwargs),
        "NilType": namedtuple('NILType', 'name'),
        "NIL": NILType('NIL'),
        "TOMBSTONE": namedtuple('_TOMBSTONE','name')("TOMBSTONE"),
    }
del NILType

#TODO: All tests pass, but might still have rare access violations probably due to need of hazard pointers in Atomic[T]

@generic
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

@generic
class ConcurrentMap[K, V](Mapping[K, V]):
    """
    A non-blocking dictionary implementation supporting multiple readers and writers.
    Concurrent updates for a given key are atomic and do not block, even during a resize.
    Any supplied factory lambdas may be used multiple times
    """
    __slots__ = ("_map", "_resizer", "_factory", "__weakref__")

    def __init__(m, initialData: dict[K, V] | Iterable[tuple[K, V]] | None = None, minCapacity: int = 64, *, factory: Callable[[K], V] | None = None):
        m._map = Atomic[_AtomicMap[K,V]](_AtomicMap[K,V](data= initialData, size= minCapacity))
        m._resizer= m._map().Resizer()
        if factory is not None and not isroutine(factory): raise TypeError(f"Factory must be a function or lambda")
        m._factory = factory

    def __getitem__(m, key: K) -> V: return m.get(key)

    def __setitem__(m, key: K, value: V): m._current(True).put(key, value)

    def __delitem__(m, key: K):
        if not m.TryRemove(key)[0]: raise KeyError(key)

    def __contains__(m, key: K) -> bool: return key in m._current()

    def __len__(m) -> int: return len(m._map())

    def __iter__(m) -> Iterator[K]:
        for k,v in m._map(): yield k

    def get(m, key: K, default: V | None = NIL) -> V | None:
        if m._factory: return m.GetOrAdd(key, m._factory)

        val, found = m._current().get(key)
        if not found and default is NIL: raise KeyError(key)
        return val if found else default

    def setdefault(m, key: K, defValue: V | None = None) -> V | None:
        return m._current().put(key, defValue, only_if_absent=True)[0]

    def keys(m) -> KeysView[K]: return KeysView(m)

    def values(m) -> ValuesView[V]:
        class _ValuesView(ValuesView):
            def __iter__(self):
                for k, v in m._map(): yield v
        return _ValuesView(m)

    def items(m) -> Iterable[tuple[K, V]]:
        for entry in m._map(): yield entry

    def clear(m):
        # Atomic clear by replacing the map
        map= m._current()
        m._map.value= _AtomicMap[K,V](size= map.capacity)

    #TODO: addValue factory argument is ambiguous when map values are themselves callables
    def GetOrAdd(m, key: K, addValue: V | Callable[[K], V]) -> V:
        map= m._current(True)
        val, good = map.get(key)
        if good: return val

        value = addValue(key) if isroutine(addValue) else addValue
        #if not istype(value, (V, None)): raise TypeError(f"Value must be of type {V} or None")

        return map.put(key, value, only_if_absent=True)[0]

    #TODO: addValue factory argument is ambiguous when map values are themselves callables
    def AddOrUpdate(m, key: K, addValue: V | Callable[[K], V], updateValue: Callable[[K, V], V]) -> V:
        map= m._current(True)

        while True:
            val, found= map.get(key)

            if not found:
                value = addValue(key) if isroutine(addValue) else addValue
                result, good= map.put(key, value, only_if_absent=True)
                if not good: continue
                return result

            if not isroutine(updateValue): return val

            result, good= map.change_value(key, val, updateValue(key, val))
            if good: return result

    def TryAdd(m, key: K, value: V) -> bool:
        return m._current(True).put(key, value, only_if_absent=True)[1]

    def TryUpdate(m, key: K, newValue: V, comparisonValue: V) -> bool:
        return m._current().change_value(key, comparisonValue, newValue)[1]

    def TryRemove(m, key: K, value: V | None | NILType = NIL) -> tuple[bool, V | None]:
        result, good= m._current().remove(key, value)
        return good, result

    # TODO: Support size reduction by half when map.count/map.capacity < .25
    def _current(m, checkSize: bool = False) -> _AtomicMap[K,V]:
        if checkSize: return m._resizer.resize(m._map)
        return m._resizer.finishResize() or m._map()

    def __repr__(m) -> str: return f"{nameOf(type(m))}()"

@generic
class ConcurrentQue[T]:
    """
    A non-blocking FIFO queue implementation supporting multiple readers and writers.
    """
    __slots__ = ("_que", "_resizer", "__weakref__")

    def __new__(cls, *args, **kwargs):
        if cls is ConcurrentQue:
            # Match against the 'args' sequence itself to infer generic type [T]
            match args:
                case [[*items], *_] if items: cls = cls[type(items[0])]

                # Case 2: Handle Iterators specifically to avoid data loss
                case [Iterator() as it, *rest]:
                    it_type, it_init = itertools.tee(it)

                    # Create the instance and manually call __init__ with the teed iterator
                    instance = super().__new__(cls[type(first(it_type, object()))])
                    instance.__init__(it_init, *rest, **kwargs)
                    return instance

                case [Iterable() as it, *_]: cls = cls[type(first(it, object()))]

                case _:cls = cls[object]

        return super().__new__(cls)

    def __init__(m, seq: Iterable[T] | None = None, minCapacity: int = 32):
        if hasattr(m, "_que"): return

        m._que = Atomic[_AtomicQue[T]](_AtomicQue[T](size=minCapacity))
        m._resizer = m._que().Resizer()

        if seq is not None:
            for item in seq: m.enqueue(item)

    def enqueue(m, item: T):
        if item is None: raise ValueError("None cannot be enqueued")
        m._current(True).enqueue(item)

    def dequeue(m) -> T | None:
        """Returns the next item from the queue, or None if the queue is empty."""
        return m._current().dequeue()

    def tryDequeue(m) -> T | None:
        """Attempts to remove and return the object at the beginning of the queue."""
        return m.dequeue()

    def tryPeek(m) -> T | None:
        """Attempts to return the object at the beginning of the queue without removing it."""
        return m._current().peek()

    def clear(m):
        # Atomic clear by replacing the queue
        que = m._current()
        m._que.value= _AtomicQue[T](size=que.capacity)

    @property
    def count(m) -> int: return m._current().count

    def __len__(m) -> int: return m.count

    def __iter__(m) -> Iterator[T]:
        # Non-snapshot iteration following FIFO order
        return m._que().__iter__()

    def _current(m, checkSize: bool = False) -> _AtomicQue[T]:
        if checkSize: return m._resizer.resize(m._que)
        return m._resizer.finishResize() or m._que()

    def __repr__(m) -> str: return f"{nameOf(type(m))}(count={m.count})"

@generic
class _AtomicQue[T](AtomicArray[object]): #Base class is deliberately a "reference" type
    """
    Internal fixed-size circular queue implementation extending AtomicArray.
    Uses atomic head and tail counters for lock-free FIFO operations.
    """
    __slots__ = ("head", "tail", "__weakref__")

    def __init__(m, size: int):
        super().__init__(size)
        m.head = Atomic[int](0)
        m.tail = Atomic[int](0)

    def enqueue(m, item: T):
        if item is None: raise ValueError("None cannot be enqueued")

        while m.changeitem(m.head() % m.capacity, None, item) is not None:
            if m.count >= m.capacity: raise RuntimeError("Queue full")

        m.head.inc()

    def dequeue(m) -> T | None:
        while (item := m.swapitem(m.tail() % m.capacity, None)) is None:
            if m.count == 0: return None

        m.tail.inc()
        return item

    def peek(m) -> T | None: return m[m.tail() % m.capacity]

    @property
    def count(m) -> int: return m.head() - m.tail()

    @property
    def version(m) -> int: return m.head() + m.tail()

    @property
    def capacity(m) -> int: return len(m)

    def __iter__(m) -> Iterator[T]:
        # Non-snapshot iteration: re-evaluates indices to detect changes during iteration
        #TODO: Improve this
        i = m.tail()
        while i < m.head():
            if (item := m[i % m.capacity]) is not None:
                yield item
            i += 1

    class Resizer(Atomic[tuple]):
        """
        Handles concurrent resizing by copying elements to a larger _AtomicQue.
        """
        def resize(m, targetQue: Atomic[_AtomicQue[T]]):
            que = targetQue()
            if que.count < que.capacity * 0.75: return que

            # State: (targetRef, pendingQue, pendingIdx, activeThreadCount)
            state = (targetQue, type(targetQue)(type(que)(size=que.capacity * 2)), Atomic(0), Atomic(0))

            while que.count >= que.capacity * 0.75 and (m.change(None, state) is None) and targetQue() is not que:
                m.value = None
                que = targetQue()
                state[1].value= type(que)(size=que.capacity * 2)

            return m.finishResize() or targetQue()

        def finishResize(m) -> _AtomicQue[T]:
            if (state := m()) is None: return None
            _targetQue, _pendingQue, _pendingIdx, _resizeCnt = state

            que = _targetQue()
            if (pending := _pendingQue()) is None or pending is que: return que

            _resizeCnt.inc()

            while True:
                ver, capacity, t, count = que.version, que.capacity, que.tail(), que.count

                # Parallel copy of active slots
                while (idx := _pendingIdx.inc() - 1) < count:
                    if (item := que[(t + idx) % capacity]) is not None: pending[idx] = item

                if ver == que.version: break
                _pendingIdx.value = 0 # Restart if concurrent changes occurred during copying

            pending.head.value = max(count, que.count)

            _resizeCnt.dec()
            while _resizeCnt() > 0: pass # Spin-wait for all threads to finish copying

            # Atomically swap the new queue into the target state
            if _targetQue.change(que, pending) is not pending:
                _pendingQue.value= None
                m.change(state, None)

            return pending

@generic
class _AtomicMap[K,V](AtomicArray[tuple[K, V]]):
    """
    Internal fixed-size map implementation extending AtomicArray.
    Uses double hashing for probe sequences.
    """
    __slots__ = ("_usedSlots", "_count", "version", "__weakref__")

    def __init__(m, data: dict[K, V] | Iterable[tuple[K, V]] | None = None, size: int= None):
        if data and not istype(data, dict): data = dict(data)
        data= data or {}

        size= max(size or 0, len(data), 16)
        sz = 16
        while sz < size: sz <<= 1  # double hashing currently depends on capacity as a power of 2

        super().__init__(sz)
        m._usedSlots = Atomic[int](0) # Number of non-None slots (items + tombstones)
        m._count = Atomic[int](0) # Number of mapped entries
        m.version = Atomic[int](0) # Increases with each change to this map

        for k, v in data.items(): m.put(k, v) #TODO: Type checking??


    def __len__(m) -> int: return m._count()

    def __contains__(m, key: K) -> bool:
        return m._findEntry(key)[0] >= 0

    def __iter__(m) -> Iterator[tuple[K,V]]:
        return filter(lambda tup: tup not in (TOMBSTONE, None), super().__iter__())

    @property
    def load(m) -> float: return m._usedSlots() / m.capacity

    @property
    def capacity(m) -> int: return super().__len__()

    def clear(m):
        # Override clear to use None instead of defaultOf[T]() which might be ()
        for i in range(m.capacity): m[i] = None

    def get(m, key: K) -> tuple[V, bool]:
        idx, item= m._findEntry(key)
        return item[1] if item else None, idx >= 0

    def _findEntry(m, key: K) -> tuple[int, tuple[K,V] | None]:
        # Double hashing step: must be relatively prime to array size.
        # For power-of-2 sizes, an odd number works.
        h, sz = hash(key), m._len # NOTE: Accessing private state from super class for perf
        h1, h2 = h % sz, ((h // sz) % sz) | 1
        first_avail = None

        for i in range(sz):
            idx = (h1 + i * h2) % sz
            item = m._data[idx] # NOTE: Accessing private state from super class for perf

            if item is None: return ~idx, None
            if item is TOMBSTONE: first_avail = first_avail or ~idx; continue
            if item[0] == key: return idx, item

        if first_avail is None:
            raise RuntimeError(f"Map full! counts: {m._count()} / {m._usedSlots()} sz: {sz} for key '{key}'")

        return first_avail, TOMBSTONE  # first_avail will be negative

    def put(m, key: K, value: V, only_if_absent: bool = False) -> tuple[V|None, bool]:
        while True:
            idx, item = m._findEntry(key)

            if idx >= 0:
                if only_if_absent: return item[1], False

                if (result := m.changeitem(idx, item, (key, value))) is not item: return result[1], False
                m.version.inc()
                return value, True

            if m.changeitem(~idx, item, (key, value)) is item:
                if item is None: m._usedSlots.inc()
                m._count.inc(); m.version.inc()
                return value, True

    def remove(m, key: K, comperand: V | None | NILType = NIL) -> tuple[V | None, bool]:
        while True:
            idx, item = m._findEntry(key)
            if idx < 0: return None, False

            if comperand is not NIL and item[1] != comperand: return None, False
            if m.changeitem(idx, item, TOMBSTONE) is not item: continue

            m._count.dec()
            m.version.inc()
            return item[1], True

    def change_value(m, key: K, old_value: V, new_value: V) -> tuple[V|None, bool]:
        while True:
            idx, item = m._findEntry(key)
            if idx < 0: return None, False
            if item[1] != old_value: return item[1], False
            if m.changeitem(idx, item, (key, new_value)) is item:
                m.version.inc()
                return new_value, True

    class Resizer(Atomic[tuple]):
        def resize(m, targetMap: Atomic[_AtomicMap[K,V]]):
            map = targetMap()

            if map.load < 0.75: return map

            state= (targetMap, type(targetMap)(type(map)(size= map.capacity * 2)), Atomic(0), Atomic(0))

            while map.load >= 0.75 and m.change(None, state) is None:
                if targetMap() is map and targetMap().load >= 0.75: break
                m.value= None
                map = targetMap()

            return m.finishResize() or map

        def finishResize(m) -> _AtomicMap[K,V]:
            if (state:= m()) is None: return None
            _targetMap, _pendingMap, _rehashIdx, _rehashCnt = state

            map = _targetMap()
            if (pending:= _pendingMap()) is None or pending is map: return map

            _rehashCnt.inc()

            while True:
                ver = map.version()

                while (idx := _rehashIdx.inc() - 1) < map.capacity:
                    item = map[idx] #NOTE: Using superclass AtomicArray functionality
                    if item is not None and item is not TOMBSTONE:
                        pending.put(item[0], item[1], only_if_absent=False)

                if ver == map.version(): break
                _rehashIdx.value = 0

            _rehashCnt.dec()
            while _rehashCnt() > 0: pass #spin wait until all participating threads have populated 'pending'

            if _targetMap.change(map, pending) is not pending:
                #NOTE: targetMap can be safely changed during a resize, in which case pending is no longer used
                _pendingMap.value= None
                m.change(state, None)

            return pending



