import inspect
from typing import Any, Callable

def Try(action: Callable, *args: Any, onErr: Callable[[Exception], Any] | None = None) -> Any:
    try:
        return action(*args)
    except Exception as err:
        setattr(err, "__caller_stack__", inspect.stack()[1:])
        return onErr(err) if onErr else None

#TODO: This is temporary
class Trace:
    def __lshift__(m, value):
        import ctypes
        ctypes.windll.kernel32.OutputDebugStringW(value)
        return m

trace= Trace()
