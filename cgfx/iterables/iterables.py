from typing import Iterable, TypeVar

NoMore = object()

T = TypeVar('T')

def unique(items: Iterable[T], default: T = None) -> T | None:
    """Returns the element of a single-element iterable, or None for other sequences."""
    it = iter(items)
    first = next(it, NoMore)
    return first if first is not NoMore and next(it, NoMore) is NoMore else default

def first(items: Iterable[T], default: T = None) -> T | None:
    """Returns the first element of an iterable, or an optional default if empty."""
    it = iter(items)
    first = next(it, NoMore)
    return first if first is not NoMore else default
