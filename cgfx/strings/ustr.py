class ustr(str):
    def __new__(cls, value='', *args, **kwargs):
        instance = super().__new__(cls, value)
        instance._folded = instance.casefold()
        return instance

    def __eq__(m, other):
        return isinstance(other, str) and m._folded == (other._folded if isinstance(other, ustr) else other.casefold())

    def __ne__(m, other):
        return isinstance(other, str) and m._folded != (other._folded if isinstance(other, ustr) else other.casefold())

    def __lt__(m, other):
        if not isinstance(other, str): return NotImplemented
        return m._folded < (other._folded if isinstance(other, ustr) else other.casefold())

    def __le__(m, other):
        if not isinstance(other, str): return NotImplemented
        return m._folded <= (other._folded if isinstance(other, ustr) else other.casefold())

    def __gt__(m, other):
        if not isinstance(other, str): return NotImplemented
        return m._folded > (other._folded if isinstance(other, ustr) else other.casefold())

    def __ge__(m, other):
        if not isinstance(other, str): return NotImplemented
        return m._folded >= (other._folded if isinstance(other, ustr) else other.casefold())

    def __hash__(m):
        return hash(m._folded)
