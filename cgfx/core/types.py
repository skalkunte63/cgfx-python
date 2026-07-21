import inspect
from functools import reduce
from types import MemberDescriptorType, FunctionType, CodeType
from collections.abc import Iterable
from typing import Callable, Any, get_type_hints, Annotated, get_origin
import typing
import annotationlib
import sys

from ..iterables import unique, distinct, flatmap, first
from . import Try, trace

def get_args(cls: type) -> tuple[type, ...]:
    return tuple(typing.get_args(cls) or flatmap(getattr(cls, "__args__", ())))

def asType[T](t: type[T], value: T) -> T | None:
    return value if isinstance(value, t) else None

def nameOf(obj: Any) -> str:
    if name:= getattr(obj, "__qualname__", None): return name;

    name= getattr(obj, "__name__", None)
    if inspect.isroutine(obj) and (tgt := getattr(obj, "__self__", None)):
        prefix= f"{nameOf(type(tgt))}."
        if not name.startswith(prefix): name= prefix + name;
    return name

def getOuterClass(cls: type) -> type | None:
    """
    If the argument is a nested type, returns the type object for its immediate outer or enclosing class, 
    or None if the argument is not a nested type.
    """
    if not isinstance(cls, type): return None
    
    qualname = getattr(cls, "__qualname__", "")

    # Example: TopLevel.Nested -> ["TopLevel", "Nested"]
    # Example: TopLevel.method.<locals>.LocalInMethod -> ["TopLevel.method.<locals>", "LocalInMethod"]
    outer_name = first(qualname.rsplit(".", 1)[0:-1])
    if not outer_name: return None
    if outer_name.endswith(".<locals>"): return None

    # For local classes, the outer name might end with <locals>
    # e.g., 'TopLevel.method.<locals>'

    if not (module:= sys.modules.get(cls.__module__)): return None
    curr = reduce(lambda obj, name: obj and getattr(obj, name, None), outer_name.split("."), module)
    return asType(type, curr)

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
#     return asType(typ, v) or Try(typ, v, onErr=lambda _: def_value)

class defaultOf[T]:
    def __class_getitem__(cls, item):
        t= get_args(super().__class_getitem__(item))[0]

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

def getMemberValues(obj: Any, withProps: bool= False, all: bool= False) -> dict[str, Any]:
    def isAccessor(name: str, v: Any) -> bool:
        return (v is MemberDescriptorType or inspect.ismodule(v) or not (inspect.isroutine(v) or inspect.isclass(v) or asType(property, v) or v is None)) and name != "_fields_" and not name.startswith("__")

    def isField(name: str, v: Any) -> bool:
        return (v is MemberDescriptorType or inspect.ismodule(v) or not (inspect.isroutine(v) or inspect.isclass(v) or asType(property, v) or v is None)) and name != "_fields_" and not name.startswith("__")

    filter= isAccessor if withProps else isField
    filter= filter if not all else lambda k, v: True
    slots= set(k for k, v in inspect.getmembers_static(obj) if filter(k, v))
    return {k: v for k, v in inspect.getmembers(obj) if k in slots}

def getBases(obj: type | Any) -> tuple[type, ...]:
    """
    Returns the direct base classes of the object's class.

    _
    """
    cls= asType(type, obj) or type(obj)
    return tuple(filter(lambda t: not inspect.isabstract(t), cls.__bases__))

def getHierarchy(obj: Any) -> tuple[type, ...]:
    """
    Returns the base classes of the object's class, including the class itself.

    _
    """
    cls= asType(type, obj) or type(obj)
    mro= cls.__mro__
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

