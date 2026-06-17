from collections.abc import Iterable
from typing import Callable, Any, get_type_hints
import annotationlib
import sys

from cgfx.iterables import unique, distinct, flatmap
from .core import Try, trace

def asType[T](t: type, value: T) -> T | None:
    return value if isinstance(value, t) else None

def getReturnType(func: Callable[..., Any], default: type|None = None) -> type | None:
    """
    Determines the return type of the function or property.

        :param default: A type to return if func has inaccessible type info **(e.g., lambdas)**.
                        If `None` or `type(None)` is specified, the function will return None.

        :return: The return type of the function or property if available, `default` otherwise.`
    """
    target = getattr(func, 'fget', func) # returns fget for a property OR func itself

    # Try evaluating hints. This might fail if types are not yet defined (forward references).
    # If evaluation fails (i.e., returns None), attempt to retrieve the raw annotation.
    # In Python 3.14+, annotations might be retrieved via __annotate__ function.
    # We try to get them via annotationlib if available, or fallback to __annotations__.
    return Try(lambda: get_type_hints(target).get('return')) \
        or Try(lambda: annotationlib.get_annotations(target, format=annotationlib.Format.FORWARDREF).get('return')) \
        or Try(lambda: getattr(target, '__annotations__', {}).get('return')) \
        or (default if default is not type(None) else None)

# def ProjectAs[T](v: Any, def_value: T | None) -> T | None:
#     if v is None or def_value is None: return v
#     typ= type(def_value)
#     return asType(typ, v) or Try(typ, v, onErr=lambda _: def_value)

def default_of[T](t: type[T]) -> T:
    if t in (int, str, bool, float, list, dict, set, tuple): return t()
    if hasattr(t, '__default_of__'): return t.__default_of__()
    return None

# TODO: Optimize
def calc_sizeof(obj: Any, dump: Callable[[str], None] = None) -> int:
    """
    Recursively calculates the size in bytes of the object and any child attributes held by the object.
    """
    seen_ids = set()
    info = list[str]()

    def fmtSize(s: int, nm:str, ob: Any, pad: int) -> int:
        if (dump and nm): info.append(f"{'  ' * pad}{nm}: {type(ob).__name__} -> {s} bytes")
        return s

    def size(o, nm: str = "", pad: int=0):
        obj_id = id(o)
        if obj_id in seen_ids or o is None: return fmtSize(0, nm, o, pad)
        seen_ids.add(obj_id)
        
        sz = sys.getsizeof(o)

        match o:
            case str() | bytes() | bytearray(): return fmtSize(sz, nm, o, pad)
            case dict(): sz += sum(size(k, pad=pad + 1) + size(v, k, pad + 1) for k, v in o.items())
            case Iterable(): sz += sum(size(i) for i in o)

        slots= getattr(o, '__slots__', ())
        if (not slots) and (orig := getattr(type(o), '__origin__', None)): slots= getattr(orig, '__slots__', ())
        if slots: sz += sum(size(getattr(o, slot), nm + "." + slot, pad+1) for slot in slots)

        if hasattr(o, '__dict__'): sz += size(o.__dict__, nm + ".__dict__", pad+1)
        
        return fmtSize(sz, nm, o, pad)

    res=  size(obj, "obj", pad= 1)
    if dump: info.reverse(); dump("\n".join(info))
    return res

type_cache = {} #TODO: make thread safe for concurrent operations

# Simplest direct usage:
#     class Thing:
#         __class_getitem__ = classmethod(types.realizeGeneric)
#
def realizeGeneric(cls, args: type):
    typeKey= (cls, args)

    assert not hasattr(cls, '__origin__')

    def nameOf(t: type) -> str:
        return t.__name__ if t.__module__ == str.__module__ else f"{t.__module__}.{t.__name__}"

    if (res := type_cache.get(typeKey, None)) is not None: return res

    typeParams= tuple(flatmap(getattr(cls, '__type_params__', ())))
    typeParamNames= ",".join(map(lambda p: p.__name__, typeParams))

    argTypes= tuple(flatmap(args))
    argTypeNames= ",".join(map(nameOf, argTypes))
    if (len(argTypes) != len(typeParams)): raise TypeError(f"{cls.__name__}[{typeParamNames}] must have exactly {len(typeParams)} type arguments")
    if not argTypes or unique(distinct(argTypes)) is Any: return cls

    name= f"{cls.__name__}[{argTypeNames}]"
    new_cls = type(name, (cls,), {"__slots__": (), "__module__": cls.__module__, "__orig_class__": args, "__args__": args, "__origin__": cls})
    type_cache[typeKey] = new_cls

    trace << f"[Info ] Realized {cls.__name__}[{typeParamNames}] -> {new_cls.__name__} (argTypes: {argTypeNames})"

    return new_cls

# TODO: Implement support for optional covariance on a generic type?
class generic_subclass(type):
    @property
    def args(m) -> type | tuple[type, ...] | None: return getattr(m, "__args__", None)

    @property
    def origin(m) -> type: return getattr(m, "__origin__", m)

    def __getitem__(cls, typeArgs: type) -> type: return realizeGeneric(cls, typeArgs)
    # def __instancecheck__(cls, instance: Any) -> bool: return isinstance(instance, cls.origin)

