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
#TODO: Buffer in the background and output text after a short delay to allow multiple traces to be accumuleted.
class Trace:
    _MAX_BUF_SIZE = 2048  # Max chars that fit in a 4096-byte memory buffer

    def __init__(m) -> None:
        m._que = ThreadPoolExecutor(max_workers=1)

    def __lshift__(m, that: Any) -> Trace:
        m._que.submit(m._send, that)
        return m

    def write(m, value: Any) -> None: m << value

    def _send(m, value: Any) -> None:
        import ctypes
        buf = str(value)

        while len(buf) > 0:
            idx= buf[:m._MAX_BUF_SIZE].rfind('\n')
            out = buf[:idx] if idx >= 0 else buf
            buf= buf[len(out)+(idx>=0):]
            ctypes.windll.kernel32.OutputDebugStringW(out)

trace= Trace()
