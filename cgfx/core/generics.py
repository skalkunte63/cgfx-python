import types
from abc import ABCMeta
from itertools import repeat
from typing import Any, TypeVar, Generic

from . import trace
from .types import get_args, isBuiltin, asType, getBases
from ..iterables import unique, distinct, flatmap, first
from ..strings import formatAsLine as fmt, dumpObj

type_cache = {} #TODO: make thread safe for concurrent operations

def generictype(cls):
    """A decorator applied to a generic class to enable strong-typed realization."""
    setattr(cls, "__class_getitem__", classmethod(realizeGeneric))
    return cls

def get_params(cls: type) -> tuple[TypeVar, ...]:
    return tuple(flatmap(getattr(cls, "__type_params__", ()) or getattr(cls, "__parameters__", ())))

def realizeGeneric(cls: type, args: type | tuple[type, ...]):
    if cls is Generic or not issubclass(cls, Generic) or not get_params(cls): raise TypeError(f"{cls.__name__} is not a supported generic type")

    def nameOf(t: type) -> str:
        return t.__name__ if isBuiltin(t) else f"{t.__module__}.{t.__name__}"

    mapping= _TypeMapping(cls, args)
    typeKey= (cls, mapping.args)

    if mapping.isRealized and (res := type_cache.get(typeKey, None)) is not None: return res

    new_bases= (cls,)
    if mapping.isRealized:
        realized_bases= tuple(_realizeBase(b, mapping) for b in getBases(cls))
        new_bases= (_rebaseType(cls, realized_bases),)

    name= f"{cls.__name__}[{ ",".join(map(nameOf, mapping.args)) }]"
    traits= {"__slots__": (), "__module__": cls.__module__, "__origin__": cls, "__orig_class__": args, "__args__": args, "__type_params__": mapping.params }
    new_cls = types.new_class(name, new_bases, exec_body=lambda ns: ns.update(traits))

    if not _isUnrealizedGeneric(new_cls):
        _amendClosures(new_cls, *zip(mapping.params, mapping.args))
        type_cache[typeKey] = new_cls

    trace << f"[Note] Realized {cls.__name__}[{fmt(mapping.params).strip("(),")}] -> {fmt(new_cls)}"
    return new_cls

def _realizeBase(base: type, subTypeMap: _TypeMapping) -> type:
    return realizeGeneric(base.__origin__, _TypeMapping(base).resolveArgs(subTypeMap).args) if _isUnrealizedGeneric(base) else base

#TODO: Arrange to use this once per realized type (currently used twice)
#TODO: This does not yet update all possible members (e.g., properties)
def _amendClosures(new_cls: type, *pairs: tuple[Any, Any]):
    def make_cell(val): return (lambda: val).__closure__[0]

    def map_cell(cell: types.CellType):
        data = cell.cell_contents

        # return first(make_cell(new) for old, new in pairs if data is old) or cell

        for old, new in pairs:
            if data is old: return make_cell(new)
            if isinstance(data, TypeVar) and data.__name__ == old.__name__:
                trace << f"[Error] Cell data {data.__name__} matched with name comparison {old.__name__} for {new_cls.__name__}"
                return make_cell(new)
        return cell

    values= list(getattr(new_cls, name, None) for name in dir(new_cls)) # TODO: use getMemberValues

    for attr in values:
        if not isinstance(attr, types.FunctionType): continue
        if not attr.__closure__: continue

        assert isinstance(attr.__closure__, tuple)

        new_closure = tuple(map(map_cell, attr.__closure__))

        if new_closure != attr.__closure__:
            trace << f"[Note] Updating method {attr.__name__}: {fmt(attr.__closure__)} -> {fmt(new_closure)}"

            new_func = types.FunctionType(attr.__code__, attr.__globals__, attr.__name__, attr.__defaults__, tuple(new_closure), attr.__kwdefaults__)
            new_func.__annotations__ = attr.__annotations__
            new_func.__doc__ = attr.__doc__
            new_func.__module__ = attr.__module__
            setattr(new_cls, attr.__name__, new_func)


def _rebaseType(cls: type, new_bases: tuple[type]) -> type:
    """
    Returns a new type with the same name and methods as cls`that inherits from new_bases

    NOTE: hidden references to the old base are automatically adjusted
    """

    if {*getBases(cls)} == {*new_bases}: return cls

    # Extract the original class's namespace
    # We exclude attributes that are automatically managed by Python for the original class
    excluded = { '__dict__', '__weakref__', '__module__', '__doc__', '__abstractmethods__', '_abc_impl', '__slots__' }
    namespace = {name:value   for name, value in cls.__dict__.items() if name not in excluded }
    namespace['__module__'] = cls.__module__ # Ensure the module name is preserved

    # Clone the class 'cls' with the designated base types
    # Use types.new_class to handle metaclass resolution correctly if new_base has one
    new_cls = types.new_class(cls.__name__, new_bases, exec_body=lambda ns: ns.update(namespace))

    # update closure references to the original base type
    _amendClosures(new_cls, (cls, new_cls)) #TODO: Support multiple bases

    trace << f"[Note] Rebased {cls.__name__}{fmt(getBases(cls))} -> {fmt(new_cls)}{fmt(getBases(new_cls))}\n{dumpObj(new_cls)}"

    return new_cls

def _isUnrealizedGeneric(cls: type) -> bool:
    if cls is Generic or not issubclass(cls, Generic): return False
    return not (args:= get_args(cls)) or any(isinstance(a, TypeVar) for a in args)

class _TypeMapping:

    @property
    def params(m) -> tuple[TypeVar, ...]: return m._params

    @property
    def args(m) -> tuple[type|TypeVar, ...]: return m._args

    @property
    def isRealized(m) -> bool: return not any(isinstance(t, TypeVar) for t in m._args)

    def resolveArgs(m, mapping: _TypeMapping) -> _TypeMapping:
        return _TypeMapping(m._cls, tuple(map(lambda t: mapping[t] or t, m._args)))

    def __init__(m, cls: Generic, args: type | tuple[type, ...] = None):
        m._cls= cls
        m._params= get_params(cls)
        m._args= tuple(flatmap(args or ())) or get_args(cls) or m._params
        if len(m._args) != len(m._params): raise TypeError(f"{cls.__name__}[{m._params}] should have {len(m._params)} type arguments")
        if any(filter(lambda t: t is Any, m._args)): raise TypeError(f"{cls.__name__}[{m._params}] should not have 'Any' type arguments")

    def __getitem__(m, key: TypeVar | str) -> Any:
        k= asType(TypeVar, key).__name__ or key
        return first(typ for T, typ in zip(m._params, m._args) if k == T.__name__)

# Obsolete metaclass to realize generic type instances as full types derived from the generic super class.
class ___generic_subclass(ABCMeta):
    def __getitem__(cls, typeArgs: type | tuple[type, ...]) -> type:
        return realizeGeneric(cls, typeArgs)

    # @classmethod
    # def __prepare__(meta, name, bases, **kw) -> dict[str, Any]: return super().__prepare__(name, bases, **kw)
    # def __new__(meta, name, bases, namespace, /, **kwargs): return super().__new__(meta, name, bases, namespace, **kwargs)
    # def __init__(meta, *args, **kwargs): super().__init__(meta)
    # def __init_subclass__(meta, **kwargs): super().__init_subclass__(kwargs)
    # def __subclasscheck__(meta, subclass) -> bool: return super().__subclasscheck__(subclass)
    # def __instancecheck__(meta, instance: Any) -> bool: return super().__instancecheck__(instance)
