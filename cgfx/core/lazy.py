import threading
from typing import Callable, Generic, TypeVar, Any, get_args, get_type_hints
import inspect

from . import errors, types
from cgfx.iterables import first
from .thread_local import ThreadLocal
from .core import Try, trace
from .atomics import AtomicObj

T = TypeVar('T')

# noinspection PyStatementEffect
class Lazy(Generic[T]):
    __orig_class__ = None  # Placeholder for typing metadata
    _cache = {}

    def __new__(cls, *args, **kwargs):
        if cls is Lazy:
            factory, defValue, onErr = cls._bindCtorArgs(*args, **kwargs)

            if factory is None: raise TypeError("Lazy factory may not be None")
            if isinstance(factory, Lazy): return factory

            sig = inspect.signature(factory)
            if param := first(p for p in sig.parameters.values() if p.default is p.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)):
                raise TypeError(f"Lazy factory must be a zero-argument callable, but {factory.__name__} requires argument '{param.name}'")

            type_T = Any if not defValue else type(defValue)
            type_T = types.getReturnType(factory, type_T)

            cls= cls.__class_getitem__(type_T) if type_T is not Any else cls

        return super().__new__(cls)

    # TODO: defValue can also be a Callable.
    # TODO: try and omit or deallocate init method from closure after successful evaluation
    def __init__(m, factory: Callable[[], T], defValue: T | None = None, onError: Callable[[Exception], Any] | None = None):
        if hasattr(m, '_result'): return

        m._defValue = defValue
        m._result = AtomicObj[tuple[T]]()
        m._tls = m.EvalContext(factory, onError or errors.Throw)

        trace << (f"[Note] Instance of {type(m)} (Result Type: {m.ResultType.__name__})")

    @property
    def ResultType(m) -> type: return m.__orig_class__ or object

    @property
    def value(m) -> T: return m()

    def _load(m) -> tuple[T]:
        if not (tmp:= m._tls()): return (m._defValue,)
        final_result = m._result.change(None, tmp) or tmp
        if final_result is tmp: m._tls = lambda: final_result
        return final_result

    def __call__(m) -> T: return (m._result.value or m._load())[0]
    def __repr__(m) -> str: return f"Lazy({m._result})"

    @classmethod
    def __class_getitem__(cls, type_T: type):
        # Capture the actual argument type T and return a specialized version of the class
        if type_T in cls._cache: return cls._cache[type_T]
        if type_T is Any: return cls

        name = f"{cls.__name__}[{getattr(type_T, '__name__', str(type_T))}]"
        new_cls = type(name, (cls,), {"__orig_class__": type_T})
        cls._cache[type_T] = new_cls

        trace << (f"[Note] Realized {new_cls.__name__}")

        return new_cls

    @classmethod
    def _bindCtorArgs(cls, *args, **kwargs) -> tuple[Callable[[], T] | None, T | None, Callable[[Exception], Any] | None]:
        # Deconstruct expected constructor arguments: factory, defValue, onError
        sig = inspect.signature(cls.__init__)
        bound_args = sig.bind_partial(None, *args, **kwargs)
        bound_args.apply_defaults()
        return tuple(list(bound_args.arguments.values())[1:])


    class EvalContext(ThreadLocal[bool]):
        def __init__(m, factory: Callable[[], T], on_error: Callable[[Exception], Any] | None = None):
            super().__init__(lambda: False)
            m._onErr = on_error
            m._factory = factory

        @property
        def _isRecursive(m) -> bool: return m.value

        def _eval(m) -> tuple[T] | None:
            if m._isRecursive: return None
            with m: return (m._factory(),)

        def __call__(m) -> tuple[T] | None: return Try(m._eval, onErr=lambda e: (m._onErr(e), None)[1])
        def __enter__(m): m.value= True; return m
        def __exit__(m, exc_type: Exception | None, exc_val, exc_tb): m.value= False; return False


