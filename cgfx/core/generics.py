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
    # if cls is Generic or not issubclass(cls, Generic) or not get_params(cls): raise TypeError(f"{cls.__name__} is not a supported generic type")
    if not (issubclass(cls, Generic) or hasattr(cls, "__origin__")) or not get_params(cls): raise TypeError(f"{cls.__name__} is not a supported generic type")

    if not _isUnrealizedGeneric(cls): trace << f"[Error] {cls.__name__}[{fmt(get_args(cls))}] is already realized"

    # actual_cls is the original generic class (e.g., SimpleGeneric, NestedOuter, DerivedGenericDecorated)
    # If cls is already a realized type, we want its origin.
    # If it's an amended clone from Nested specialization, we also want its origin.
    origin = getattr(cls, "__origin__", cls)

    def nameOf(t: type) -> str:
        return t.__name__ if isBuiltin(t) else f"{t.__module__}.{t.__name__}"

    mapping= _TypeMapping(origin, args)
    # Use the specific cls (the one requested) in the cache key if it's a subclass
    typeKey= (cls, mapping.args)

    if mapping.isRealized and (res := type_cache.get(typeKey, None)) is not None: return res

    new_bases= (cls,)
    if mapping.isRealized:
        # Base generic might need realization with subclass's mapping
        realized_bases= tuple(_realizeBase(b, mapping) for b in getBases(cls))
        new_bases= (_rebaseType(cls, realized_bases),)

    name= f"{cls.__name__}[{ ",".join(map(nameOf, mapping.args)) }]"
    traits= {"__slots__": (), "__module__": cls.__module__, "__origin__": origin, "__orig_class__": args, "__args__": args, "__type_params__": mapping.params }
    new_cls = types.new_class(name, new_bases, exec_body=lambda ns: ns.update(traits))

    # We must ensure that methods from cls (and its bases) are available on new_cls
    # and specialized if they were not inherited via rebase
    if mapping.isRealized:
        for src in (cls,) + cls.__mro__:
            if src is object or src is Generic: continue
            for k, v in src.__dict__.items():
                if k not in new_cls.__dict__ and k not in ("__dict__", "__weakref__", "__module__", "__doc__", "__abstractmethods__", "_abc_impl"):
                    setattr(new_cls, k, v)
        
        # Ensure we also amend with any outer parameters if this is an inherited generic
        # but wait, mapping already contains all resolved arguments for the entire hierarchy.

    if not _isUnrealizedGeneric(new_cls):
        # Amend closures with all parameters in the hierarchy
        all_params = mapping.params
        all_args = mapping.args
        _amendClosures(new_cls, *zip(all_params, all_args))
        type_cache[typeKey] = new_cls

    trace << f"[Note] Realized {cls.__name__}[{fmt(mapping.params).strip("(),")}] -> {fmt(new_cls)}"
    return new_cls

def _realizeBase(base: type, subTypeMap: _TypeMapping) -> type:
    return realizeGeneric(base.__origin__, _TypeMapping(base).resolveArgs(subTypeMap).args) if _isUnrealizedGeneric(base) else base

#TODO: Arrange to use this once per realized type (currently used twice)
def _amendClosures(new_cls: type, *pairs: tuple[Any, Any]):
    def make_cell(val): return (lambda: val).__closure__[0]

    def map_cell(cell: types.CellType):
        data = cell.cell_contents

        for old, new in pairs:
            if data is old: return make_cell(new)
            # Match by name if it's a TypeVar. We must check data and old for TypeVar-ness.
            if isinstance(data, TypeVar) and (isinstance(old, TypeVar) or hasattr(old, "__name__")) and data.__name__ == getattr(old, "__name__", None):
                return make_cell(new)
        return cell

    def process_func(func):
        if not isinstance(func, types.FunctionType) or not func.__closure__:
            return func

        new_closure = tuple(map(map_cell, func.__closure__))
        if new_closure == func.__closure__:
            return func

        new_func = types.FunctionType(func.__code__, func.__globals__, func.__name__, func.__defaults__, new_closure, func.__kwdefaults__)
        new_func.__annotations__ = func.__annotations__
        new_func.__doc__ = func.__doc__
        new_func.__module__ = func.__module__
        return new_func

    # Handle all attributes, including inherited ones that need amendment
    # We must not modify bases, so we create local copies in new_cls
    for attr_name in dir(new_cls):
        if attr_name.startswith("__") and attr_name not in ("__init__", "__str__", "__repr__", "__call__"):
            continue
            
        # We need to get the actual object without triggering descriptors
        attr = None
        for base in new_cls.__mro__:
            if attr_name in base.__dict__:
                attr = base.__dict__[attr_name]
                break
        
        if attr is None: continue

        new_attr = None
        if isinstance(attr, types.FunctionType):
            new_attr = process_func(attr)
        elif isinstance(attr, classmethod):
            new_f = process_func(attr.__func__)
            if new_f is not attr.__func__: new_attr = classmethod(new_f)
        elif isinstance(attr, staticmethod):
            new_f = process_func(attr.__func__)
            if new_f is not attr.__func__: new_attr = staticmethod(new_f)
        elif isinstance(attr, property):
            new_fget = process_func(attr.fget)
            new_fset = process_func(attr.fset)
            new_fdel = process_func(attr.fdel)
            if new_fget is not attr.fget or new_fset is not attr.fset or new_fdel is not attr.fdel:
                new_attr = property(new_fget, new_fset, new_fdel, attr.__doc__)
        elif isinstance(attr, type) and hasattr(attr, "__class_getitem__"):
            # Nested generic class. To isolate it, we MUST clone it for this outer realization
            # if it hasn't been cloned yet.
            if attr_name not in new_cls.__dict__:
                nested_traits = {k: v for k, v in attr.__dict__.items() if k not in ("__dict__", "__weakref__")}
                origin = getattr(attr, "__origin__", attr)
                params = getattr(attr, "__type_params__", ())
                def setup_nested(ns):
                    ns.update(nested_traits)
                    ns["__origin__"] = origin
                    ns["__type_params__"] = params
                new_nested = types.new_class(attr.__name__, (attr,), exec_body=setup_nested)
                setattr(new_cls, attr_name, new_nested)
                # Recursively amend the cloned nested class
                _amendClosures(new_nested, *pairs)
            else:
                # If it's already local, just recursively amend it
                _amendClosures(attr, *pairs)

        if new_attr and new_attr is not attr:
            setattr(new_cls, attr_name, new_attr)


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
    
    # Also ensure it has __origin__ so it can be further realized if needed
    setattr(new_cls, "__origin__", getattr(cls, "__origin__", cls))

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
