import sys
import inspect
import builtins
from importlib import import_module
from concurrent.futures.thread import ThreadPoolExecutor
from typing import Any, Callable

type ErrHandler = Callable[[Exception], Any]

def Try(action: Callable, *args: Any, onErr: ErrHandler | None = None) -> Any:
    try:
        return action(*args)
    except Exception as err:
        setattr(err, "__caller_stack__", inspect.stack()[1:])
        return onErr(err) if onErr else None

def internal(obj: Any= None, /, **aliases: Any) -> Any:
    """Keeps a name off a module's public surface while leaving it usable as a bare name inside it.

    Names go into a private copy of the calling module's __builtins__, so they resolve anywhere in
    that module but are not attributes of it and cannot be imported from it. The keyword form binds
    nothing and needs no cleanup; a "module:attr" string defers the import to first use, for targets
    that would be circular at load time:

        internal(fmt= "..strings:formatAsLine")

    The decorator form installs the name but cannot hide it, since 'def' rebinds it in module
    globals after the decorator returns; follow it with 'del <name>' to complete the job.

    NOTE: must run before any 'def' that uses the names -- a function captures its builtins when it
    is created, not when it is called.
    """
    g= sys._getframe(1).f_globals
    ns= _privateBuiltins(g)

    if obj is not None: ns[obj.__name__]= obj
    for name, target in aliases.items():
        ns[name]= _lazyAlias(ns, name, target, g.get("__package__")) if isinstance(target, str) else target

    return obj

def _privateBuiltins(g: dict) -> dict:
    """The calling module's own builtins namespace, branched off the real one on first use."""
    ns= g.get("__builtins__")
    ns= vars(ns) if inspect.ismodule(ns) else ns  # CPython hands __main__ the module, other modules its dict

    if ns is None or ns.get("__private_to__") != g.get("__name__"):
        ns= g["__builtins__"]= {**(ns or vars(builtins)), "__private_to__": g.get("__name__")}
    return ns

def _lazyAlias(ns: dict, name: str, target: str, package: str | None) -> Callable:
    """A shim that imports "module:attr" on first call and replaces itself with it."""
    def alias(*args, **kwargs):
        modname, _, attr= target.partition(":")
        ns[name]= fn= getattr(import_module(modname, package), attr)
        return fn(*args, **kwargs)

    alias.__name__= alias.__qualname__= name
    return alias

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
