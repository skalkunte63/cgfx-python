import itertools
import types
from abc import ABCMeta
from collections.abc import Callable
from typing import Any, TypeVar, Generic

from . import trace, errors
from .types import get_args, isBuiltin, asType, getBases, getHierarchy
from ..iterables import unique, distinct, flatmap, first
from ..strings import formatAsLine as fmt, dumpObj, format_as_table

type_cache = {} #TODO: make thread safe for concurrent operations

#TODO: Nested generics should implicitly be parameterized by their outer type mapping at realization time

def generictype(cls):
    """A decorator applied to a generic class to enable strong-typed realization."""
    setattr(cls, "__class_getitem__", classmethod(realizeGeneric))
    if hasattr(cls, "__origin__"): setattr(cls, "__origin__", cls)
    return cls

def get_params(cls: type) -> tuple[TypeVar, ...]:
    return tuple(flatmap(getattr(cls, "__type_params__", ()) or getattr(cls, "__parameters__", ())))

def realizeGeneric(cls: type, args: type | tuple[type, ...], outerType: type | None = None):
    if cls is Generic or not issubclass(cls, Generic) or not get_params(cls): raise TypeError(f"{cls.__name__} is not a supported generic type")

    assert _isUnrealizedGeneric(cls), f"{cls.__name__} is already realized or is not generic"

    def nameOf(t: type) -> str:
        return t.__name__ if isBuiltin(t) else f"{t.__module__}.{t.__name__}"

    cls= _get_generic_origin(cls)

    mapping= _TypeMapping(cls, args)
    typeKey= (cls, mapping.args, outerType)

    if mapping.isRealized and (res := type_cache.get(typeKey, None)): return res

    trace << f"<Begin> Realizing {cls.__name__}[{fmt(get_params(cls)).strip("(),")}] (mapping: {fmt(mapping.params)} -> {fmt(mapping.args)}; outer: {fmt(outerType)})"

    baseCls= cls
    if mapping.isRealized:
        realized_bases= tuple(_realizeBase(b, mapping) for b in getBases(cls))
        baseCls= _rebaseType(cls, realized_bases)

    name= f"{cls.__name__}[{ ",".join(map(nameOf, mapping.args)) }]"
    traits= {"__slots__": (), "__module__": cls.__module__, "__origin__": cls, "__orig_class__": args, "__args__": args, "__type_params__": mapping.params }
    if cls.__qualname__ != cls.__name__: traits["__qualname__"]= f"{cls.__qualname__}[{ ",".join(map(nameOf, mapping.args)) }]"
    new_cls = types.new_class(name, (baseCls,), exec_body=lambda ns: ns.update(traits))

    if not _isUnrealizedGeneric(new_cls):
        # Amend closures with all parameters in the hierarchy
        pairs = list(zip(mapping.params, mapping.args))
        if outerType:
            outer_mapping = _TypeMapping(outerType)
            pairs.extend(zip(outer_mapping.params, outer_mapping.args))
        _amendClosures(new_cls, *pairs)
        type_cache[typeKey] = new_cls

    trace << f"<End> Realized {cls.__name__}[{fmt(mapping.params).strip("(),")}] -> {fmt(new_cls)}"

    # Wrap nested generics in _NestedType
    # We look at the origin class (cls) to find nested generics it might have defined
    for name, attr in cls.__dict__.items():
        if isinstance(attr, type) and issubclass(attr, Generic) and _isUnrealizedGeneric(attr):
            setattr(new_cls, name, _NestedType(attr, new_cls))

    return new_cls

def _realizeBase(base: type, subTypeMap: _TypeMapping) -> type:
    return realizeGeneric(base, _TypeMapping(base).resolveArgs(subTypeMap).args) if _isUnrealizedGeneric(base) else base

#TODO: Arrange to use this once per realized type (currently used twice)
def _amendClosures(new_cls: type, *pairs: tuple[TypeVar|type, type], allowClone: bool= False) -> None:
    from types import FunctionType as function

    def make_cell(val): return (lambda: val).__closure__[0]
    def _areSame(a, b):
        return a is b or (isinstance(a, TypeVar) and isinstance(b, TypeVar) and a.__name__ == b.__name__)

    def map_cell(cell: types.CellType):
        data = cell.cell_contents
        return first(make_cell(new) for old, new in pairs if _areSame(data, old)) or cell

    def tryamend(func):
        if not isinstance(func, types.FunctionType) or not func.__closure__: return func

        new_closure = tuple(map(map_cell, func.__closure__))
        if new_closure == func.__closure__: return func

        new_func = types.FunctionType(func.__code__, func.__globals__, func.__name__, func.__defaults__, new_closure, func.__kwdefaults__)
        new_func.__module__ = func.__module__
        new_func.__annotations__ = func.__annotations__
        new_func.__doc__ = func.__doc__
        return new_func

    def amendObj(funcs: tuple[function, ...], build_new_f: Callable[..., Any]):
        new_f = tuple(map(tryamend, funcs))
        return build_new_f(*new_f) if new_f != funcs else None

    def getMembers(cls: type, exclude: Callable[[str], bool] = None) -> dict[str, Any]:
        members= dict()
        included= (lambda s: not exclude(s)) if exclude else True
        mro= tuple(itertools.takewhile(lambda t: t not in (Generic, object), cls.__mro__))

        for name in filter(included , dir(cls)):
            attr = first(t.__dict__[name] for t in mro if name in t.__dict__)
            if attr is not None: members[name] = attr

        return members

    includes= ("__call__","__eq__","__format__","__ge__","__gt__","__init__","__le__","__lt__","__ne__","__repr__","__slots__","__str__")
    members= getMembers(new_cls, lambda name: name.startswith("__") and name not in includes)
    changes= {}

    # Handle all attributes, including inherited ones that need amendment
    # We must not modify bases, so we create local copies in new_cls
    for mbrName, member in members.items():
        match (new_mbr := member):
            case function(): new_mbr = tryamend(member)
            case classmethod(): new_mbr = amendObj((member.__func__,), classmethod)
            case staticmethod(): new_mbr = amendObj((member.__func__,), staticmethod)
            case property(): new_mbr = amendObj((member.fget, member.fset, member.fdel), property)
            case type(): new_mbr= _amendClosures(member, *pairs, allowClone= True)
            case _: trace << f"[Trace] Unhandled attribute type: {type(member)} -> {mbrName} = {member}"

        if new_mbr and new_mbr is not member:
            changes[mbrName] = new_mbr

    if changes:
        trace << f"[TYPES] {"Cloning" if allowClone else "Amending"} {new_cls.__name__} with:\n{format_as_table(changes)}"

        if allowClone: return _cloneType(new_cls, overrides= changes)

        for name, val in changes.items(): setattr(new_cls, name, val)

    if not changes: trace << f"[Warn ] No changes to {new_cls.__name__}"

    return new_cls

def _cloneType(cls: type, bases: tuple[type]|None= None, overrides: dict[str, Any] = None) -> type:
    attrs= cls.__dict__
    excluded = {'__dict__', '__weakref__', '__module__', '__doc__', '__abstractmethods__', '_abc_impl'}
    excluded.update(flatmap(attrs.get("__slots__", ())))

    namespace = overrides or {}
    namespace.update({k: v for k, v in attrs.items() if k not in namespace and k not in excluded})
    if cls.__qualname__ != cls.__name__: namespace["__qualname__"] = cls.__qualname__
    namespace['__module__'] = cls.__module__  # Ensure the module name is preserved

    return types.new_class(cls.__name__, bases or cls.__bases__, exec_body=lambda ns: ns.update(namespace))


def _rebaseType(cls: type, new_bases: tuple[type]) -> type:
    """
    Returns a new type with the same name and methods as cls`that inherits from new_bases

    NOTE: hidden references to the old base are automatically adjusted
    """

    if {*getBases(cls)} == {*new_bases}: return cls

    new_cls= _cloneType(cls, new_bases)
    _amendClosures(new_cls, (cls, new_cls))
    
    trace << f"[Note] Rebased {cls.__name__}{fmt(getBases(cls))} -> {fmt(new_cls)}{fmt(getBases(new_cls))}\n{dumpObj(new_cls)}"

    return new_cls

def _get_generic_origin(cls: type) -> type | None:
    clsdict= cls.__mro__[0].__dict__
    return clsdict["__origin__"] if "__origin__" in clsdict else cls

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

class _NestedType:
    def __init__(self, nested: type, enclosing: type):
        self._nested = nested
        self._enclosing = enclosing

    def __getattr__(self, name):
        return getattr(self._nested, name)

    def __getitem__(self, args):
        return realizeGeneric(self._nested, args, self._enclosing)

    def __call__(self, *args, **kwargs):
        return self._nested(*args, **kwargs)

    def __repr__(self):
        return f"NestedType({self._nested.__name__}, enclosing={self._enclosing.__name__})"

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
