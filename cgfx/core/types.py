import inspect
from builtins import isinstance as istype
from functools import reduce
from types import MemberDescriptorType, FunctionType, CodeType, GenericAlias
from collections.abc import Iterable, Callable
from typing import get_type_hints, Annotated, get_origin, Generator, Any, TypeVar
from ctypes import ArgumentError
import typing
import annotationlib
import sys

from . import Try, trace


class asType[T]:
    """A type casting function that returns None if its sole argument is not of the specified type."""

    impl_cache = {}  # TODO: make thread safe for concurrent operations

    # Placeholder definition for static type checking to see this as a callable
    def __call__(self, value: Any) -> T | None: raise NotImplementedError
    def __new__(cls, *args, **kwargs): raise ArgumentError("asType must be invoked with type arguments, e.g. asType[int](obj)")

    def __class_getitem__(cls, typ: type[T]) -> Callable[[Any], T | None]:
        if func := asType.impl_cache.get(typ, None): return func

        T: type= typing.get_args(super().__class_getitem__(typ))[0] # validates args

        assert typ is T

        def _asType(value: Any) -> T | None: return value if istype(value, T) else None

        asType.impl_cache[typ]= _asType
        return _asType #TODO enrich with annotations/type hints

def nameOf(obj: Any) -> str:
    if name:= getattr(obj, "__qualname__", ''): return name;

    name= getattr(obj, "__name__", '')
    if inspect.isroutine(obj) and (tgt := getattr(obj, "__self__", None)):
        prefix= f"{nameOf(type(tgt))}."
        if not name.startswith(prefix): name= prefix + name;
    return name

def typename(t: type|TypeVar|GenericAlias) -> str:
    if istype(t,GenericAlias): return f"{typename(t.__origin__)}[{','.join(map(typename, t.__args__))}]"
    if istype(t,TypeVar): return repr(t).strip('~') # Coerce to recent syntax for invariant type vars.
    return t.__name__ if isBuiltin(t) or istype(t,TypeVar) else f"{t.__module__}.{t.__qualname__}"

def isNested(cls: type) -> bool:
    return (outer:= [*_splitTypeName(cls.__qualname__)][-2:-1]) and outer[0] != "<locals>"

def getOuterClass(cls: type) -> type | None:
    """
    If the argument is a nested type, returns the type object for its immediate outer or enclosing class, 
    or None if the argument is not a nested type.
    """
    if not istype(cls.__class__, type): return None  # NOTE: a type proxy instance like _NestedType in generics will delegate __class__
    
    qualname = getattr(cls, "__qualname__", "")

    # Example: TopLevel.Nested -> ["TopLevel", "Nested"]
    # Example: TopLevel.method.<locals>.LocalInMethod -> ["TopLevel.method.<locals>", "LocalInMethod"]
    outer_name = [*_splitTypeName(qualname)][0:-1]
    if not outer_name: return None
    if outer_name[-1] == "<locals>": return None

    # For local classes, the outer name might end with <locals>
    # e.g., 'TopLevel.method.<locals>'

    if not (module:= sys.modules.get(cls.__module__)): return None
    curr = reduce(lambda obj, name: obj and getattr(obj, name, None), outer_name, module)
    return asType[type](curr)

def enumOuterClasses(cls: type) -> Iterable[type]:
    """Enumerates all outer classes of a given type from the innermost to the outermost."""
    outer = cls
    while outer := getOuterClass(outer): yield outer

def _splitTypeName(name: str) -> Generator[str, None, None]:
    depth = 0
    start = 0

    for i, char in enumerate(name):
        if char == '.' and depth == 0:
            # Yield the segment from the last start index to the current dot
            if segment:= name[start:i]: yield segment
            start = i + 1  # Move start past the dot
        depth += (char == '[') - (char == ']') # Increase or decrease depth based on bracket

    if segment := name[start:]: yield segment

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



# def ProjectAs[T](v: Any, def_value: T | None) -> T | None:
#     if v is None or def_value is None: return v
#     typ= type(def_value)
#     return AsType[typ](v) or Try(typ, v, onErr=lambda _: def_value)

class defaultOf[T]:
    def __class_getitem__(cls, types):
        t= typing.get_args(super().__class_getitem__(types))[0]

        if istype(t, GenericAlias): t= t.__origin__
        if t in (int, str, bool, float, list, dict, set, tuple, complex): return lambda: t()
        if hasattr(t, '__default_of__'): return t.__default_of__
        return lambda: None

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

def getMemberValues(obj: Any, withProps: bool= False, all: bool= False) -> dict[str, Any]:
    def isAccessor(name: str, v: Any) -> bool:
        return (v is MemberDescriptorType or inspect.ismodule(v) or not (inspect.isroutine(v) or inspect.isclass(v) or asType[property](v) or v is None)) and name != "_fields_" and not name.startswith("__")

    def isField(name: str, v: Any) -> bool:
        return (v is MemberDescriptorType or inspect.ismodule(v) or not (inspect.isroutine(v) or inspect.isclass(v) or asType[property](v) or v is None)) and name != "_fields_" and not name.startswith("__")

    filter= isAccessor if withProps else isField
    filter= filter if not all else lambda k, v: True
    special= map(lambda s: f"__{s}__", ("name", "qualname", "base", "bases","mro"))
    result= {k: getattr(obj, k) for k in special if hasattr(obj, k)}
    slots= set(k for k, v in inspect.getmembers_static(obj) if filter(k, v))
    result.update({k: v for k, v in inspect.getmembers(obj) if k in slots})
    return result

def getBases(obj: type | Any) -> tuple[type, ...]:
    """
    Returns the direct base classes of the object's class.

    _
    """
    cls= asType[type](obj) or type(obj)
    return tuple(filter(lambda t: not inspect.isabstract(t), cls.__bases__))

def getHierarchy(obj: Any) -> tuple[type, ...]:
    """
    Returns the base classes of the object's class, including the class itself.

    _
    """
    cls= asType[type](obj) or type(obj)
    mro= cls.__mro__
    return tuple(c for c in mro if not inspect.isabstract(c))

def getInterfaces(obj: Any) -> tuple[type, ...]:
    """
    Returns the "interfaces" (ABCs) implemented by the object's class.

    In Python, this typically means classes in the MRO that are marked as ABCs
    or specifically intended to be interfaces.
    """
    mro= (asType[type](obj) or type(obj)).__mro__
    return tuple(c for c in mro if inspect.isabstract(c))

def getMetaclass(obj: Any) -> type:
    """
    Returns the metaclass of the object's class.

    --
    """
    return type((asType[type](obj) or type(obj)))

def codeToFunction(code: CodeType, globals: dict[str, Any] = None, name: str = None) -> FunctionType:
    """
    Creates a function object from a CodeType object.
    
    :param code: The code object to convert.
    :param globals: The globals dictionary to use for the function. If None, the globals of the caller are used.
    :param name: The name of the function. If None, code.co_name is used.
    """
    return FunctionType(code, globals or sys._getframe(1).f_globals, name or code.co_name)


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
        res.extend(a for a in typing.get_args(target)[1:] if istype(a, attrType))

    # Check for __metadata__ (from @attribute decorators)
    # We use a set to avoid duplicates if the same attribute object was somehow added twice
    # (e.g. if @attribute was used on an Annotated type that already had it, though unlikely)
    if hasattr(target, "__metadata__"):
        for a in target.__metadata__:
            if isinstance(a, attrType) and a not in res:
                res.append(a)

    return res

