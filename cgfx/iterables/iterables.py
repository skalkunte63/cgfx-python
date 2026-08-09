from typing import Iterable, Iterator

NoMore = object()

def unique[T](items: Iterable[T], default: T = None) -> T | None:
    """Returns the element of a single-element iterable, or None for other sequences."""
    it = items if isinstance(items, Iterator) else iter(items)
    first = next(it, NoMore)
    return first if first is not NoMore and next(it, NoMore) is NoMore else default

def first[T](items: Iterable[T], default: T = None) -> T | None:
    """Returns the first element of an iterable, or an optional default if empty."""
    return next(items if isinstance(items, Iterator) else iter(items), default)

def distinct[T](items: Iterable[T]) -> Iterable[T]:
    """Yields unique elements from an iterable, preserving the order of their first occurrence."""
    seen = set()
    for item in filter(lambda i: i not in seen, items):
        seen.add(item)
        yield item

def flatmap[T](*args: T | Iterable[T]) -> Iterable[T]:
    """
    Generates a sequence of T from a variable number of positional arguments of type T or Iterable[T].

    NOTE: None elements are ignored and omitted, and no attempt is made to force all elements to be of the same type (T).
    """
    for arg in args:
        match arg:
            case None: pass
            case str() | bytes(): yield arg
            case _ if isinstance(arg, Iterable): yield from arg
            case _: yield arg
