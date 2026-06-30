import inspect
from abc import ABCMeta
from itertools import repeat
from collections.abc import Iterable
from typing import Callable, Any, get_origin, TypeVar

from ..iterables import unique, distinct, flatmap, first
from . import Try, trace
from .stacks import getMyCaller
from .types import get_args, isBuiltin

type_cache = {} #TODO: make thread safe for concurrent operations

def get_params(cls: type) -> tuple[TypeVar, ...]:
    return tuple(flatmap(getattr(cls, "__type_params__", ()) or getattr(cls, "__parameters__", ())))

def _getGenericMap(cls: type) -> Iterable[tuple[TypeVar, type]]:
    return zip(get_params(cls), get_args(cls))

def _resolveGenericArgs(cls, args: type | tuple[type, ...], caller: Callable = None) -> tuple[type, ...]:
    typeParams= get_params(cls)
    argTypes= tuple(flatmap(args)) or tuple(repeat(object, len(typeParams))) #TODO: The 'or' part should happen when __args__ is populated

    # TODO: for static class methods this can also work. For Try(lambda) may need to stack crawl more
    if not inspect.ismethod(caller): return argTypes
    if (not (callerMap := _getGenericMap(type(caller.__self__)))): return argTypes

    def mapType(argType) -> type:
        if (not isinstance(argType, TypeVar)): return argType
        return first(tup[1] for tup in callerMap if argType.__name__ == tup[0].__name__) or argType

    result= tuple(map(mapType, argTypes))
    trace << f"[TYPES] Resolved generic args from {type(caller.__self__)}: {argTypes} -> {result}"
    return result

def realizeGeneric(cls, args: type | tuple[type, ...], *, caller: Callable = None):
    assert not hasattr(cls, "__origin__")
    from ..strings import to_single_string

    def nameOf(t: type) -> str:
        return t.__name__ if isBuiltin(t) else f"{t.__module__}.{t.__name__}"

    argTypes= _resolveGenericArgs(cls, args, caller)
    typeKey= (cls, argTypes)

    if (res := type_cache.get(typeKey, None)) is not None: return res

    typeParams= get_params(cls)
    typeParamNames= ",".join(map(lambda p: p.__name__, typeParams))

    if (len(argTypes) != len(typeParams)): raise TypeError(f"{cls.__name__}[{typeParamNames}] should have {len(typeParams)} type arguments")
    if any(filter(lambda t: t is Any, argTypes)):
        trace << f"[Error] 'Any' cannot be a generic argument"
        return cls

    name= f"{cls.__name__}[{ ",".join(map(nameOf, argTypes)) }]"
    new_cls = type(name, (cls,), {"__slots__": (), "__module__": cls.__module__, "__orig_class__": args, "__args__": args, "__origin__": cls, "__type_params__": typeParams})
    type_cache[typeKey] = new_cls

    trace << f"[Info ] Realized {cls.__name__}[{typeParamNames}] -> {new_cls.__name__} (called by {to_single_string(caller)})"
    return new_cls


# A metaclass to realize generic type instances as full types derived from the generic super class.
class generic_subclass(ABCMeta):

    def typeOf(cls, type: TypeVar | type) -> type:
        if not isinstance(type, TypeVar): return type
        return first(tup[1] for tup in _getGenericMap(cls) if type.__name__ == tup[0].__name__) or type

    @property
    def args(m) -> type | tuple[type, ...] | None: return getattr(m, "__args__", None)

    @property
    def origin(m) -> type: return getattr(m, "__origin__", m)

    def __getitem__(cls, typeArgs: type) -> type:
        return realizeGeneric(cls, typeArgs, caller= getMyCaller())
