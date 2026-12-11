import sys
import types
import typing
import builtins
import threading
from pkgutil import resolve_name
from ctypes import ArgumentError
from functools import reduce
from types import GenericAlias, FunctionType as function
from collections.abc import Callable, Iterable, Iterator
from typing import Any, TypeVar, Generic
from builtins import isinstance as istype

from . import trace, Try
from ..iterables import flatmap, first, unique

#DONE: when T is a generic alias like tuple[K,V], T should be realized using the __origin__ type
#TODO: Add support for more generic type parameters like: Ellipsis, TypeVarTuple, etc.
#TODO: Add type parameter default support, possible covariance and contravariance.
#TODO: Realization should preserve and update TypeVar references in annotations
#TODO: Support @generic on class or static methods with independent TypeVars
#TODO: Generic funcs should have a realized name perhaps.
#TODO: Ensure support for generic static class methods and possibly other native callables

# 'fmt' is internal to this module. It is installed into a module-private __builtins__ rather
# than into module globals, so it resolves as a bare name throughout this file but is not
# reachable as cgfx.core.generics.fmt and cannot be imported from this module.
# The shim replaces itself with cgfx.strings.formatAsLine on first call -- __setitem__ returns
# None, so 'or' always falls through to the call. Resolving at load time would be circular:
# cgfx.strings -> cgfx.core.types -> cgfx.core.generics
# NOTE: must precede every 'def' below -- a function captures its builtins when it is created, so
# anything defined above this line would not see 'fmt'. vars(builtins) is a snapshot; names added
# to the real builtins afterwards are not visible in this module.
fmt: Callable[...,str] # Placeholder symbol declaration for internal function

globals()["__builtins__"] = {
        **vars(builtins),
        "fmt": lambda *args, **kwargs: __builtins__.__setitem__("fmt", (fn := resolve_name("cgfx.strings:formatAsLine"))) or fn(*args, **kwargs),
        #"TypeCache": lambda *args, **kwargs: __builtins__.__setitem__("TypeCache", (fn := resolve_name("cgfx.core.collections:ConcurrentMap"))) or fn
    }

# generic_cache caches realized generic classes and functions.
generic_cache : 'ConcurrentMap[tuple,type]|dict'


def get_args(cls: type) -> tuple[type, ...]:
    return tuple(typing.get_args(cls)) or (*flatmap(cls.__dict__.get("__args__", ())),)

def get_params(cls: type) -> tuple[TypeVar, ...]:
    return tuple(flatmap(getattr(cls, "__type_params__", ()) or getattr(cls, "__parameters__", ())))

def generic(obj):
    """A decorator applied to a generic class or function to enable strong-typed realization."""
    return _makeGenerictype(obj) if istype(obj, type) else _makeGenericfunc(obj)

def _realizeGeneric(cls: type, args: type | tuple[type, ...], outerType: type | None = None):
    from .types import getOuterClass, enumOuterClasses, typename
    if not _isUnrealizedGeneric(cls): raise TypeError(f"{cls.__name__} is already realized or not supported")

    def realizeBase(base: type) -> type: return _realizeGeneric(base, mapping) if _isUnrealizedGeneric(base) else base

    mapping= _TypeMapping(cls).resolveArgs(args) # NOTE: 'args' should match the spec: _TypeMapping | type | TypeVar | Iterable[type|TypeVar]
    cls= _get_generic_origin(cls)
    typeKey= (cls, mapping.args, outerType)

    if res := generic_cache.get(typeKey, None): return res

    trace << f"<Begin> Realizing {cls.__name__}{mapping}; (outer: {fmt(outerType)})"

    argNames= ",".join(map(typename, mapping.args))
    name= f"{cls.__name__}[{argNames}]"
    qname = f"{outerType.__qualname__}.{name}" if outerType else cls.__qualname__ + f"[{argNames}]"
    __args__= unique(mapping.args) or mapping.args
    traits= dict(__qualname__= qname, __slots__= (), __module__= cls.__module__, __origin__= cls, __orig_class__= __args__, __args__= __args__, __type_params__= mapping.params)

    baseCls= _remakeType(cls, mapBase= realizeBase) if mapping.isRealized else cls
    new_cls = types.new_class(name, (baseCls,), exec_body=lambda ns: ns.update(traits))

    if not _isUnrealizedGeneric(new_cls):
        if outerType:= outerType or getOuterClass(cls):
            outerTypes= filter(_isParameterizedType, (outerType, *enumOuterClasses(outerType)))
            mapping= reduce(lambda m, ot:m.extend(_TypeMapping(ot)), outerTypes, mapping)

        new_cls = generic_cache.setdefault(typeKey, _amendClosures(new_cls, baseCls, mapping))

        #TODO: Remove this in favor of parsing the type name or evaluating it
        if module := sys.modules.get(cls.__module__): setattr(module, new_cls.__qualname__, new_cls) # To support cgfx.core.types.getOuterClass()

    trace << f"<End> Realized {fmt(new_cls)}"

    return new_cls

def _makeGenerictype(cls):
    if not _isParameterizedType(cls): raise TypeError(f"{fmt(cls)} is not a generic type, '@generic' is not applicable")

    #TODO: Arrange a default __new__ so instantiating an unrealized generic either throws, or maps type args to 'object'
    setattr(cls, "__class_getitem__", classmethod(_realizeGeneric))
    if hasattr(cls, "__origin__"): setattr(cls, "__origin__", cls)
    return cls

def _makeGenericfunc(f):
    if not istype(f, function) or not (tvars := get_params(f)): raise TypeError(f"{fmt(f)} is not a generic function, '@generic' is not applicable")
    argc= len(tvars)

    class factory[*Ts]:
        def __class_getitem__(cls, types: type | tuple[type, ...]):
            args = types if istype(types, tuple) else (types,)
            typeKey= (f, args, None)
            if fn := generic_cache.get(typeKey, None): return fn

            if len(args) != argc: raise TypeError(f"{f.__name__}{list(tvars)} expects {argc} type argument(s), got {len(args)}")
            fn= generic_cache.setdefault(typeKey, _amendFnClosure(f, _TypeMapping(tvars, args)))
            fn.__args__= args
            return fn

        def __new__(cls, *args, **kwargs): raise TypeError(f"{f.__name__}{list(tvars)} expects {argc} type argument(s)")

    return factory

def _amendClosures(new_cls: type, srcCls: type= None, mappings: Iterable[tuple[type | TypeVar, type]]= None) -> type:
    for name, v in _editMembers(new_cls, srcCls, mappings): setattr(new_cls, name, v)
    return new_cls

def _amendFnClosure(func: function, mappings: Iterable[tuple[type | TypeVar, type]]= None) -> function:
    """Remakes func with its closure cells remapped per mappings; returns func unchanged when nothing is remapped."""
    from types import CellType

    def amendCell(cell: CellType) -> CellType:
        from .types import typename
        def toCell(val): return (lambda: val).__closure__[0]
        def _areSame(a, b): return a is b or (istype(a, TypeVar) and istype(b, TypeVar) and a.__name__ == b.__name__)
        def runtimeType(t: type): return t.__origin__ if istype(t, GenericAlias) else t

        data = cell.cell_contents
        if not (new_cell:= first(toCell(runtimeType(new)) for old, new in mappings if _areSame(data, old))): return cell

        if _areSame(new_cell.cell_contents, data) and istype(new_cell.cell_contents, TypeVar):
            raise TypeError(f"Unresolved reference to generic parameter '{typename(data)}'")

        return new_cell

    if not istype(func, function) or not func.__closure__ or not mappings: return func

    def onErr(err: Exception): raise TypeError(f"Error realizing function '{fmt(func)}'") from err

    new_closure = Try(lambda: tuple(map(amendCell, func.__closure__)), onErr= onErr)
    if new_closure == func.__closure__: return func

    new_func = function(func.__code__, func.__globals__, func.__name__, func.__defaults__, new_closure, func.__kwdefaults__)
    new_func.__module__ = func.__module__
    new_func.__annotations__ = func.__annotations__
    new_func.__doc__ = func.__doc__
    return new_func

def _editMembers(new_cls: type, srcCls: type= None, mappings: Iterable[tuple[type | TypeVar, type]]= None) -> Iterable[tuple[str, Any]]:

    def amendFns(*funcs: function, factory: Callable[..., Any]= None):
        factory= factory or (lambda *args: unique(args))
        amended = tuple(_amendFnClosure(f, mappings) for f in funcs)
        return factory(*amended) if amended != funcs else None

    def amendMember(mbr):
        match mbr:
            case function(): return amendFns(mbr)
            case classmethod(): return amendFns(mbr.__func__, factory= classmethod)
            case staticmethod(): return amendFns(mbr.__func__, factory= staticmethod)
            case property(): return amendFns(mbr.fget, mbr.fset, mbr.fdel, factory= property)
            case _NestedType() as nested: return _NestedType(nested, new_cls)
            case type() if _isUnrealizedGeneric(mbr): return _NestedType(mbr, new_cls)
            case type() if not _isParameterizedType(mbr): return _remakeType(mbr, mappings= mappings, defaults= {"__qualname__": new_cls.__qualname__ + "." + mbr.__name__})
            case _: return mbr

    def membersOf(cls: type, select: Callable[[str], bool] = None) -> Iterable[tuple[str, Any]]:
        included= select or (lambda s: True)
        for name in filter(included, cls.__dict__): yield name, cls.__dict__[name]

    # The following attributes are types assigned during realization and should not be further amended.
    excludedNames= {"__origin__", "__args__", "__orig_class__", "__type_params__"}
    srcCls= srcCls or new_cls

    # When new_cls does not inherit from srcCls, need to map refs to srcCls to new_cls in any method closures
    # Such closure references in methods are generated when super() is used in a class method
    if not issubclass(new_cls, srcCls): mappings = [(srcCls, new_cls), *(mappings or [])]
    if not mappings: return

    for mbrName, mbr in membersOf(srcCls, lambda name: name not in excludedNames):
        if (newMbr:= amendMember(mbr)) and newMbr is not mbr: yield mbrName, newMbr

def _remakeType(cls: type, overrides: dict[str, Any] = None, mapBase: Callable[[type],type]= None, mappings: Iterable[tuple[TypeVar | type, type]]= None, *, defaults: dict= None) -> type:
    """Remake a type with the given overrides and/or base mapping."""

    bases= (*map(mapBase or (lambda b: b), cls.__bases__),)
    if not (bases != cls.__bases__ or overrides or first(_editMembers(cls, mappings=mappings))):
        return cls # Clone would be identical to cls so return it unchanged

    trace << f"[Note] Remaking {fmt(cls)} with bases {fmt(bases)} and overrides {fmt(overrides)} and mappings {fmt(mappings)}"

    attrs= cls.__dict__
    excluded = {'__dict__', '__weakref__', '__module__', '__doc__', '__abstractmethods__', '_abc_impl'}
    excluded.update(flatmap(attrs.get("__slots__", ()))) # slot member descriptors need not be copied

    traits= dict(filter(lambda kv: kv[0] not in excluded, attrs.items()))
    if cls.__qualname__ != cls.__name__: traits["__qualname__"] = cls.__qualname__
    traits.update(defaults or {})
    traits.update(overrides or {})
    traits['__module__'] = cls.__module__  # Ensure the module name is preserved

    new_cls= types.new_class(cls.__name__, bases, exec_body=lambda ns: ns.update(traits))
    return _amendClosures(new_cls, cls, mappings)

def _get_generic_origin(cls: type) -> type | None:
    """Returns the unrealized version of a generic type (effectively the generic type definition)."""
    return cls.__dict__.get("__origin__", cls)

def _isParameterizedType(cls: type) -> bool:
    """Returns True if cls is a generic type (subclass of Generic) that accepts one or more explicit type arguments."""
    return not istype(cls, (Generic, GenericAlias)) and issubclass(cls, Generic) and "__type_params__" in cls.__dict__

def _isUnrealizedGeneric(cls: type) -> bool:
    """Returns True if cls is a generic type definition, i.e., a parameterized type (subclass of Generic) that has not yet been realized."""
    if not _isParameterizedType(cls): return False
    return not (args:= get_args(cls)) or any((istype(a, TypeVar) or _isUnrealizedGeneric(a)) for a in args)

class _TypeMapping(Iterable[tuple[TypeVar, type]]):
    type ArgType= type | TypeVar | GenericAlias

    __slots__ = ("_pairs", "__weakref__")
    __match_args__ = ("params", "args")

    @property
    def params(m) -> tuple[TypeVar, ...]: return (*map(lambda p: p[0], m),)

    @property
    def args(m) -> tuple[type|TypeVar, ...]: return (*map(lambda p: p[1], m),)

    @property
    def isRealized(m) -> bool: return not any(istype(t, TypeVar) for t in m.args)

    def resolveArgs(m, mapping: ArgType | Iterable[ArgType] | _TypeMapping) -> _TypeMapping:
        """Returns a new _TypeMapping where any m.args that in this object that are TypeVars are looked up in mapping."""
        match mapping:
            case _TypeMapping(): return _TypeMapping(map(lambda p: (p[0], mapping[p[1]] or p[1]), m._pairs))
            case type() | TypeVar() | GenericAlias() | tuple() as args: return _TypeMapping(m.params, args)
            case _: raise ArgumentError(f"Invalid type argument: {fmt(mapping)}")

    def extend(m, mapping: _TypeMapping) -> _TypeMapping: return _TypeMapping((*m, *mapping))

    def __init__(m, paramSrc: Generic | Iterable[TypeVar], args: type | TypeVar | Iterable[type | TypeVar] = None):
        args = (*flatmap(args),)

        match paramSrc:
            case type() as cls if _isParameterizedType(cls): params= get_params(cls); args= args or get_args(cls) or params; m._pairs= tuple(zip(params, args)) #
            case Iterable() as typevars if args: m._pairs= tuple(zip(flatmap(typevars), args))
            case Iterable() as pairs: m._pairs= (*pairs,)
            case _: raise TypeError(f"Invalid type mapping: {paramSrc}")

        if args and len(m) != len(args): raise TypeError(f"[{m.params}] should have {len(m.params)} type arguments")
        if any(filter(lambda t: t is Any, m.args)): raise TypeError(f"Generic arguments [{m.args}] should not have 'Any' type arguments")

    def __getitem__(m, key: TypeVar | str) -> type|TypeVar:
        k= key.__name__ if istype(key, TypeVar) else key
        return first(typ for T, typ in m if k == T.__name__)

    def __iter__(m) -> Iterator[tuple[TypeVar, type|TypeVar]]: return m._pairs.__iter__()
    def __len__(m) -> int: return len(m._pairs)
    def __str__(m) -> str: return f"[{fmt(m.params).strip('(,)')}] -> [{fmt(m.args).strip('(,)')}]"
    def __repr__(m) -> str: return f"_TypeMapping({fmt(m.params)}, {fmt(m.args)})"


class _NestedType:
    """Descriptor for a nested generic type definition (an unrealized generic defined within a generic type definition)"""
    __qualname__= "nested_type"

    def __init__(m, nested: type|_NestedType, enclosing: type):
        m._nested = nested._nested if istype(nested, _NestedType) else nested
        m._enclosing = enclosing
        m.__name__= nested.__name__
        m.__qualname__= f"{enclosing.__qualname__}.{nested.__name__}"
        m.__module__= nested.__module__

    def __dir__(m): return dir(m._nested)
    def __getitem__(m, args): return _realizeGeneric(m._nested, args, m._enclosing)
    def __repr__(m): return f"_NestedType({m._nested.__qualname__}, enclosing={m._enclosing.__name__})"
    def __getattribute__(m, name): return object.__getattribute__(m, name) if name in ("_nested", "_enclosing","__qualname__") else getattr(m._nested, name)
    def __getattr__(m, name): return getattr(m._nested, name)


def _init_module():
    global generic_cache

    class _bootCache(dict):
        """
        Bootstrapping wrapper for generic_cache.

        Ensures that generic_cache is upgraded to a concurrent map as soon as the ConcurrentMap[K, V] type is realizable.
        """
        def __init__(m):
            super().__init__(m)
            m._isUpgrading = threading.local()
            m._lock = threading.RLock()

        def setdefault(m, key, default = None, /):
            return m._tryUpgrade().setdefault(key, default)

        @property
        def isUpgrading(m) -> bool: return getattr(m._isUpgrading, 'value', False)
        @isUpgrading.setter
        def isUpgrading(m, value: bool): m._isUpgrading.value= value

        def _tryUpgrade(m) -> None:
            global generic_cache

            if generic_cache is not m: return generic_cache
            if m.isUpgrading: return super()

            with m._lock:
                if generic_cache is not m: return generic_cache

                m.isUpgrading = True # recursive guard
                upgrade = Try(lambda: resolve_name("cgfx.core.collections:ConcurrentMap")[tuple, type](generic_cache, 1024))
                m.isUpgrading = False

                if upgrade:
                    generic_cache = upgrade
                    trace << f"<{threading.current_thread().name}> [Warn ] generic_cache upgraded"
                    return generic_cache

            return super()

    generic_cache = _bootCache()
    return

#Module initializer
_init_module()
