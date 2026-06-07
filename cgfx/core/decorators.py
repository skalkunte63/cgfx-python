from typing import Callable, Any
from . import types
from .lazy import Lazy

class lazy:
    """
    A decorator class that transforms a function, method, or property into a lazy-evaluated component.
    
    When applied as a decorator, it delays the execution of the underlying function until its value 
    is actually accessed. The result is typically cached for subsequent accesses.

    In this class and its methods, the parameter `m` refers to the instance of the `lazy` 
    decorator itself (equivalent to `self`).
    """

    def __init__(m, func: Callable[..., Any]):
        """
        Initializes the lazy decorator.

        This method is called exactly once when the `@lazy` decorator is applied to a function, 
        method, or property definition (typically during module import or class definition).

        :param func: The function, method, or property to be made lazy.
        """
        m._func = func
        m.__name__ = getattr(func, '__name__', 'lazy')
        # m._isProperty = isinstance(func, property)
        # m._propType = types.getReturnType(func)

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

        :param instance: The instance through which the attribute was accessed.
        :param owner: The class that owns the attribute.
        :return: The evaluated property value or a `Lazy` object wrapping the method.
        """
        if instance is None: return m

        # from annotationlib import ForwardRef
        # if fwd:= asType(ForwardRef, m._propType):
        #     m._propType= fwd.evaluate()
        #     trace << (f"[Note] ForwardRef Resolved: {m.__name__} -> {m._propType}")

        isProp = isinstance(m._func, property)
        resultType = types.getReturnType(m._func, Any)
        target = getattr(m._func, 'fget', m._func)  # returns fget for a property OR func itself
        lazyFunc = Lazy[resultType](lambda: target(instance))

        res = lazyFunc.value if isProp else lazyFunc
        setattr(instance, m.__name__, res)
        return res

    def __call__(m, *args, **kwargs) -> Any:
        """
        Invoked when the `lazy` instance itself is called. 
        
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
        if not hasattr(m, '_lazy'):
            m._lazy = Lazy(lambda: m._func(*args, **kwargs))
        return m._lazy()
