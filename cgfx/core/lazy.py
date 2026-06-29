from collections.abc import Callable
from typing import Any
import inspect

from . import errors, types, generic_subclass
from cgfx.iterables import *
from .thread_local import ThreadLocal
from .core import Try, trace
from .atomics import Atomic

class Lazy[TResult](metaclass=generic_subclass):
    __slots__ = ("_result", "_tls")

    def __new__(cls, *args, **kwargs):
        if cls is Lazy:
            factory, defValue, onErr = cls._bindCtorArgs(*args, **kwargs)

            if factory is None: raise TypeError("Lazy factory may not be None")
            if isinstance(factory, Lazy): return factory

            sig = inspect.signature(factory)
            if param := first(p for p in sig.parameters.values() if p.default is p.empty and p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)):
                raise TypeError(f"Lazy factory must be a zero-argument callable, but {factory.__name__} requires argument '{param.name}'")

            type_T = types.getReturnType(factory, type(defValue))
            cls = cls[type_T or object]

        return super().__new__(cls)

    # TODO: defValue can also be a Callable.
    def __init__(m, factory: Callable[[], TResult], defValue: TResult | None = None, onError: Callable[[Exception], Any] | None = None):
        if hasattr(m, '_result'): return

        m._result = Atomic[tuple[TResult]]()
        m._tls = m._ContextFactory[TResult](factory, defValue, onError or errors.Throw)

        trace << f"[Note] Instance of {type(m)} constructed. {type(m).__type_params__} (T= {type(m).typeOf(TResult)})"

    @property
    def ResultType(m) -> type: return type(m).typeOf(TResult)
    """Returns the type or class of the result of the factory function."""

    @property
    def value(m) -> TResult: return m()

    def _load(m) -> tuple[TResult]:
        tls= m._tls
        if not (tmp := tls()): return tls.default
        if final_result := m._result.change(None, tmp): return final_result
        m._tls = m._result
        return tmp

    def __call__(m) -> TResult: return (m._result.value or m._load())[0]
    def __repr__(m) -> str: return f"Lazy({m._result.value[0] if m._result else None})"
    def __str__(m) -> str: return str(m._result.value[0] if m._result else None)

    @classmethod
    def _bindCtorArgs(cls, *args, **kwargs) -> tuple[Callable[[], TResult] | None, TResult | None, Callable[[Exception], Any] | None]:
        # Deconstruct expected constructor arguments: factory, defValue, onError
        sig = inspect.signature(cls.__init__)
        bound_args = sig.bind_partial(None, *args, **kwargs)
        bound_args.apply_defaults()
        return tuple(list(bound_args.arguments.values())[1:])

    class _ContextFactory[T](Callable[[], tuple[T] | None], metaclass=generic_subclass):
        __slots__ = ("_onErr", "_factory", "_defvalue", "_busy")

        def __init__(m, factory: Callable[[], T | None], defValue: T | None, on_error: Callable[[Exception], Any] | None = None):
            m._onErr = on_error
            m._factory = factory
            m._defvalue = (defValue,)
            m._busy= ThreadLocal[bool](lambda: False)

        @property
        def default(m) -> tuple[T]: return m._defvalue

        @property
        def _isRecursive(m) -> bool: return m._busy.value

        def _eval(m) -> tuple[T] | None:
            if m._isRecursive: return None # Means no value was successfully computed (as opposed to (None,))
            #TODO: Why does the following cause a recursion when T is ustr which uses Lazy for Empty?
            #trace << f"My default is: {types.default_of(m.T)}"
            with m: return (m._factory(),)

        def __call__(m) -> tuple[T] | None: return Try(m._eval, onErr=lambda e: (m._onErr(e), None)[1])
        def __enter__(m): m._busy.value= True; return m
        def __exit__(m, exc_type: Exception | None, exc_val, exc_tb): m._busy.value= False; return False


