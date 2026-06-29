import inspect
from concurrent.futures.thread import ThreadPoolExecutor
from typing import Any, Callable

type ErrHandler = Callable[[Exception], Any]

def Try(action: Callable, *args: Any, onErr: ErrHandler | None = None) -> Any:
    try:
        return action(*args)
    except Exception as err:
        setattr(err, "__caller_stack__", inspect.stack()[1:])
        return onErr(err) if onErr else None

#TODO: This is temporary
class Trace:
    def __init__(m):
        m._que= ThreadPoolExecutor(max_workers=1)

    def __lshift__(m, value):
        m._que.submit(m._send, value)
        return m

    def write(m, value: Any) -> None: m << value

    def _send(m, value: Any) -> None:
        import ctypes
        ctypes.windll.kernel32.OutputDebugStringW(str(value))

trace= Trace()
