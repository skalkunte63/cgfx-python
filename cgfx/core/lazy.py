from typing import Any, Callable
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
    def _bindCtorArgs(cls, *args, **kwargs) -> tuple[Callable[[], Any] | None, Any | None, Callable[[Exception], Any] | None]:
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

class lazyinit:
    """
    A decorator class that transforms a function, method, or property into a lazyinit-evaluated component.
    
    When applied as a decorator, it delays the execution of the underlying function until its value 
    is actually accessed. The result is typically cached for subsequent accesses.

    In this class and its methods, the parameter `m` refers to the instance of the `lazyinit`
    decorator itself (equivalent to `self`).
    """

    def __init__(m, func: Callable[..., Any]):
        """
        Initializes the lazyinit decorator.

        This method is called exactly once when the `@lazyinit` decorator is applied to a function,
        method, or property definition (typically during module import or class definition).

        :param func: The function, method, or property to be made lazyinit.
        """
        m._func = func
        m.__name__ = getattr(func, '__name__', 'lazyinit')

    def __get__(m, instance: Any, owner: Any) -> Any:
        """
        Descriptor protocol method invoked when the decorated attribute is accessed on an instance.

        If the decorated element is a property:
            - On first access: Invokes the property's getter, caches the result directly on the 
              instance's __dict__ (replacing the descriptor), and returns the value.
            - Subsequent accesses: Return the cached value from the instance's __dict__ 
              without invoking this method again.

        If the decorated element is a method (or any non-property):
            - On first access: Creates a `Lazy` object wrapping the method (bound to the instance), 
              caches this `Lazy` object on the instance's __dict__, and returns it.
            - Subsequent accesses: Return the cached `Lazy` object.
            - Note: The wrapped method is expected to take only `self` (no additional arguments).

        :param instance: The instance through which the attribute was accessed. (e.g, class ustr)
        :param owner: The class that owns the attribute. (e.g., metaclass ustr_meta)
        :return: The evaluated property value or a `Lazy` object wrapping the method.
        """
        if instance is None: return m

        isProp = isinstance(m._func, property)
        resultType = types.getReturnType(m._func, Any)
        target = getattr(m._func, 'fget', m._func)  # returns fget for a property OR func itself
        lazyFunc = Lazy[resultType](lambda: target(instance))

        res = lazyFunc.value if isProp else lazyFunc
        setattr(instance, m.__name__, res)
        return res

    def __call__(m, *args, **kwargs) -> Any:
        """
        Invoked when the `lazyinit` instance itself is called.
        
        This happens when the decorator is applied to a regular function (not a class member) 
        and that function is called.

        - On first call: Invokes the underlying function with the provided arguments and caches 
           the result in a `Lazy` object stored on the decorator instance.
        - Subsequent calls: Return the cached result from the `Lazy` object. 
          Note: Arguments from subsequent calls are ignored.

        :param args: Positional arguments for the first call.
        :param kwargs: Keyword arguments for the first call.
        :return: The result of the function execution.
        """
        if not hasattr(m, '_lazy'): m._lazy = Lazy(m._func)
        return m._lazy()


