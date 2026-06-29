import inspect
import typing
from abc import ABCMeta
from itertools import repeat
from types import MemberDescriptorType, FunctionType, CodeType
from collections.abc import Iterable
from typing import Callable, Any, get_type_hints, Annotated, get_origin, TypeVar
import annotationlib
import sys

from ..iterables import unique, distinct, flatmap, first
from . import Try, trace
from .stacks import getMyCaller

# TODO: Implement support for optional covariance on a generic type?
# TODO: Deal with the metaclass hierarchy problem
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

    # @classmethod
    # def __prepare__(m, name, bases, **kw) -> dict[str, Any]: return super().__prepare__(name, bases, **kw)
    # def __new__(cls, name, bases, namespace, /, **kwargs): return super().__new__(cls, name, bases, namespace, **kwargs)
    # def __instancecheck__(cls, instance: Any) -> bool: return isinstance(instance, cls.origin)
    # def __init__(cls, *args, **kwargs): super().__init__(cls)
    # def __init_subclass__(cls, **kwargs): pass


class attribute:
    """
    A base class for metadata attributes, similar to .NET Attributes.
    When used as a decorator, it attaches itself to the target's `__metadata__` list.
    """
    def __call__(self, target: Any) -> Any:
        if not hasattr(target, "__metadata__"):
            # Some objects (like built-ins) might not allow setting attributes
            if not Try(lambda: (setattr(target, "__metadata__", []),)): return target
        target.__metadata__.append(self)
        return target

def getAttributes[T](target: Any, attrType: type[T]) -> list[T]:
    """
    Retrieves all attributes of the specified type from the target.
    Supports classes, methods, and Annotated types.
    """
    res = []
    
    # Check for Annotated metadata
    origin = get_origin(target)
    if origin is Annotated:
        res.extend(a for a in get_args(target)[1:] if isinstance(a, attrType))
    
    # Check for __metadata__ (from @attribute decorators)
    # We use a set to avoid duplicates if the same attribute object was somehow added twice
    # (e.g. if @attribute was used on an Annotated type that already had it, though unlikely)
    if hasattr(target, "__metadata__"):
        for a in target.__metadata__:
            if isinstance(a, attrType) and a not in res:
                res.append(a)
        
    return res

def asType[T](t: type[T], value: T) -> T | None:
    return value if isinstance(value, t) else None

def isBuiltin(t: type) -> bool: return t.__module__ == str.__module__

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

def get_args(cls: type) -> tuple[type, ...]:
    return tuple(typing.get_args(cls) or flatmap(getattr(cls, '__args__', ())))

def get_params(cls: type) -> tuple[TypeVar, ...]:
    return tuple(flatmap(getattr(cls, '__type_params__', ()) or getattr(cls, '__parameters__', ())))


# def ProjectAs[T](v: Any, def_value: T | None) -> T | None:
#     if v is None or def_value is None: return v
#     typ= type(def_value)
#     return asType(typ, v) or Try(typ, v, onErr=lambda _: def_value)

def default_of[T](t: type[T]) -> T:
    if t in (int, str, bool, float, list, dict, set, tuple, complex): return t()
    if hasattr(t, '__default_of__'): return t.__default_of__()
    return None

# TODO: Optimize
def calcSizeof(obj: Any, dump: Callable[[str], None] = None) -> int:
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
            case dict(): sz += sum(size(k, pad= pad+1) + size(v, k, pad+1) for k, v in o.items())
            case Iterable(): sz += sum(size(i) for i in o)
            case _ if (isBuiltin(type(o))): pass
            case _:
                pairs= getMemberValues(o)
                sz += sum(size(v, f"{nm}.{k}", pad+1) for k, v in pairs.items())

        return fmtSize(sz, nm, o, pad)

    res=  size(obj, "obj", pad= 1)
    if dump: info.reverse(); dump("\n".join(info))
    return res

type_cache = {} #TODO: make thread safe for concurrent operations



# def get_compatible_metaclass(bases, default_meta=type):
#     """
#     Calculates a metaclass compatible with all provided bases.
#
#     ---
#     """
#     needed_metas = [*distinct(m for m in (default_meta, *map(type, bases)) if m is not type)]
#
#     if not needed_metas: return default_meta
#
#     trace << f"[Info ] Compatible metaclasses: {needed_metas}"
#
#     if (meta:= unique(needed_metas)): return meta
#
#     # Create a dynamic metaclass that inherits from all required metaclasses
#     meta_name = "_".join(m.__name__ for m in needed_metas)
#     return type(meta_name, needed_metas, {})

def _getGenericMap(cls: type) -> Iterable[tuple[TypeVar, type]]:
    return zip(get_params(cls), get_args(cls))

# TODO: May want to cache args -> resolved args in the future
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




# Simplest direct usage:
#     class Thing:
#         __class_getitem__ = classmethod(types.realizeGeneric)
#
def realizeGeneric(cls, args: type | tuple[type, ...], *, caller: Callable = None):
    assert not hasattr(cls, '__origin__')
    from ..strings import to_single_string

    def nameOf(t: type) -> str:
        return t.__name__ if isBuiltin(t) else f"{t.__module__}.{t.__name__}"

    argTypes= _resolveGenericArgs(cls, args, caller)
    typeKey= (cls, argTypes)

    if (res := type_cache.get(typeKey, None)) is not None: return res

    # meta = get_compatible_metaclass((cls,), default_meta= type(cls))

    typeParams= get_params(cls)
    typeParamNames= ",".join(map(lambda p: p.__name__, typeParams))

    if (len(argTypes) != len(typeParams)): raise TypeError(f"{cls.__name__}[{typeParamNames}] should have {len(typeParams)} type arguments")
    if any(filter(lambda t: t is Any, argTypes)):
        trace << f"[Error] 'Any' cannot be a generic argument"
        return cls

    name= f"{cls.__name__}[{ ",".join(map(nameOf, argTypes)) }]"
    # new_cls = _create_subtype(meta, name, (cls,), {"__slots__": (), "__module__": cls.__module__, "__orig_class__": args, "__args__": args, "__origin__": cls, "__type_params__": typeParams})
    new_cls = type(name, (cls,), {"__slots__": (), "__module__": cls.__module__, "__orig_class__": args, "__args__": args, "__origin__": cls, "__type_params__": typeParams})
    type_cache[typeKey] = new_cls

    trace << f"[Info ] Realized {cls.__name__}[{typeParamNames}] -> {new_cls.__name__} (called by {to_single_string(caller)})"
    return new_cls


def getMemberValues(obj: Any, withProps: bool= False, all: bool= False) -> dict[str, Any]:
    def isAccessor(name: str, v: Any) -> bool:
        return (v is MemberDescriptorType or inspect.ismodule(v) or not (inspect.isroutine(v) or inspect.isclass(v) or asType(property, v) or v is None)) and name != "_fields_" and not name.startswith("__")

    def isField(name: str, v: Any) -> bool:
        return (v is MemberDescriptorType or inspect.ismodule(v) or not (inspect.isroutine(v) or inspect.isclass(v) or asType(property, v) or v is None)) and name != "_fields_" and not name.startswith("__")

    filter= isAccessor if withProps else isField
    filter= filter if not all else lambda k, v: True
    slots= set(k for k, v in inspect.getmembers_static(obj) if filter(k, v))
    return {k: v for k, v in inspect.getmembers(obj) if k in slots}

def getBases(obj: Any) -> tuple[type, ...]:
    """
    Returns the base classes of the object's class, including the class itself.

    _
    """
    mro= (asType(type, obj) or type(obj)).__mro__
    return tuple(c for c in mro if not inspect.isabstract(c))

def getInterfaces(obj: Any) -> tuple[type, ...]:
    """
    Returns the "interfaces" (ABCs) implemented by the object's class.

    In Python, this typically means classes in the MRO that are marked as ABCs
    or specifically intended to be interfaces.
    """
    mro= (asType(type, obj) or type(obj)).__mro__
    return tuple(c for c in mro if inspect.isabstract(c))

def getMetaclass(obj: Any) -> type:
    """
    Returns the metaclass of the object's class.

    --
    """
    return type((asType(type, obj) or type(obj)))

def codeToFunction(code: CodeType, globals: dict[str, Any] = None, name: str = None) -> FunctionType:
    """
    Creates a function object from a CodeType object.
    
    :param code: The code object to convert.
    :param globals: The globals dictionary to use for the function. If None, the globals of the caller are used.
    :param name: The name of the function. If None, code.co_name is used.
    """
    return FunctionType(code, globals or sys._getframe(1).f_globals, name or code.co_name)

