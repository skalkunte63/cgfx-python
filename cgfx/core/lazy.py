from collections.abc import Callable
from typing import Any, TypeVar
import inspect

from . import errors, types, generic_subclass
from cgfx.iterables import *
from .thread_local import ThreadLocal
from .core import Try, trace
from .atomics import Atomic

class Lazy[T](metaclass=generic_subclass):
    __slots__ = ("_result", "_defValue", "_tls", "__weakref__")

    def __new__(cls, *args, **kwargs):
        if cls is Lazy:
            factory, defValue, onErr = cls._bindCtorArgs(*args, **kwargs)

            if factory is None: raise TypeError("Lazy factory may not be None")
            if isinstance(factory, Lazy): return factory

            sig = inspect.signature(factory)
            if param := first(p for p in sig.parameters.values() if p.default is p.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)):
                raise TypeError(f"Lazy factory must be a zero-argument callable, but {factory.__name__} requires argument '{param.name}'")

            type_T = types.getReturnType(factory, type(defValue))
            cls = cls[type_T] if type_T else cls

        return super().__new__(cls)

    # TODO: defValue can also be a Callable (or possibly a Lazy[T]).
    def __init__(m, factory: Callable[[], T], defValue: T | None = None, onError: Callable[[Exception], Any] | None = None):
        if hasattr(m, '_result'): return

        m._defValue = defValue
        m._result = Atomic[tuple[T]]()
        m._tls = m._ContextFactory(factory, onError or errors.Throw)

        trace << f"[Note] Instance of {type(m)} constructed"

    @property
    def ResultType(m) -> type: return m.__orig_class__ or object

    @property
    def value(m) -> T: return m()

    def _load(m) -> tuple[T]:
        if not (tmp := m._tls()): return (m._defValue,)
        if final_result := m._result.change(None, tmp): return final_result
        m._tls = lambda: tmp
        return tmp

    def __call__(m) -> T: return (m._result.value or m._load())[0]
    def __repr__(m) -> str: return f"Lazy({m._result.value[0] if m._result else None})"
    def __str__(m) -> str: return str(m._result.value[0] if m._result else None)

    @classmethod
    def _bindCtorArgs(cls, *args, **kwargs) -> tuple[Callable[[], T] | None, T | None, Callable[[Exception], Any] | None]:
        # Deconstruct expected constructor arguments: factory, defValue, onError
        sig = inspect.signature(cls.__init__)
        bound_args = sig.bind_partial(None, *args, **kwargs)
        bound_args.apply_defaults()
        return tuple(list(bound_args.arguments.values())[1:])


    class _ContextFactory(ThreadLocal[bool], Callable[[], tuple[T] | None]):
        __slots__ = ("_onErr", "_factory")

        def __init__(m, factory: Callable[[], T|None], on_error: Callable[[Exception], Any] | None = None):
            super().__init__(lambda: False)
            m._onErr = on_error
            m._factory = factory

        @property
        def _isRecursive(m) -> bool: return m.value

        def _eval(m) -> tuple[T] | None:
            if m._isRecursive: return None # Means no value was successfully computed (as opposed to (None,))
            with m: return (m._factory(),)

        def __call__(m) -> tuple[T] | None: return Try(m._eval, onErr=lambda e: (m._onErr(e), None)[1])
        def __enter__(m): m.value= True; return m
        def __exit__(m, exc_type: Exception | None, exc_val, exc_tb): m.value= False; return False


