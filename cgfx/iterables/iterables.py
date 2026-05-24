from typing import Iterable, TypeVar, Optional

NoMore = object()

T = TypeVar('T')

def unique(items: Iterable[T]) -> Optional[T]:
    """Returns the element of a single-element iterable, or None for other sequences."""
    it = iter(items)
    first = next(it, NoMore)
    return first if first is not NoMore and next(it, NoMore) is NoMore else None
