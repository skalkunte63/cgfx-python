import sys
from cgfx.decorators import lazyinit

class ustr_meta(type):
    @lazyinit
    @property
    def Empty(cls) -> ustr: return cls()

class ustr(str, metaclass= ustr_meta):
    """uncased string type -- A string with a case-insensitive object identity"""
    __slots__ = ("_folded", "__weakref__")

    # Returns the default "zero" value for this type used by types.default_of()
    @classmethod
    def __default_of__(cls): return cls.Empty

    def __new__(cls, value='', *args, **kwargs):
        if isinstance(value, cls): return value # NOTE: This will call ustr.__init__ on value
        instance = super().__new__(cls, value)
        instance._folded = super(ustr, instance).casefold()
        return instance

    def __eq__(m, that):
        return isinstance(that, str) and m._folded == that.casefold()

    def __ne__(m, that):
        return isinstance(that, str) and m._folded != that.casefold()

    def __lt__(m, that):
        if not isinstance(that, str): return NotImplemented
        return m._folded < (that._folded if isinstance(that, ustr) else that.casefold())

    def __le__(m, that):
        if not isinstance(that, str): return NotImplemented
        return m._folded <= (that._folded if isinstance(that, ustr) else that.casefold())

    def __gt__(m, that):
        if not isinstance(that, str): return NotImplemented
        return m._folded > (that._folded if isinstance(that, ustr) else that.casefold())

    def __ge__(m, that):
        if not isinstance(that, str): return NotImplemented
        return m._folded >= (that._folded if isinstance(that, ustr) else that.casefold())

    def __hash__(m):return hash(m._folded)

    def casefold(m) -> str: return m._folded

    def startswith(m, prefix: str | tuple[str, ...], start: int = 0, end: int = sys.maxsize) -> bool:
        match prefix:
            case tuple(): return any(m.startswith(p, start, end) for p in prefix)
            case ustr(): return m._folded.startswith(prefix._folded, start, end)
            case str(): return m._folded.startswith(prefix.casefold(), start, end)
            case _: return False

    def endswith(m, suffix: str | tuple[str, ...], start: int = 0, end: int = sys.maxsize) -> bool:
        match suffix:
            case tuple(): return any(m.endswith(s, start, end) for s in suffix)
            case ustr(): return m._folded.endswith(suffix._folded, start, end)
            case str(): return m._folded.endswith(suffix.casefold(), start, end)
            case _: return False
