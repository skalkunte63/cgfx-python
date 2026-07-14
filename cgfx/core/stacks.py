import sys
import gc
import inspect
from typing import Any
from collections.abc import Iterable, Callable
from _types import CodeType, FrameType
from inspect import ismethod, isroutine, isfunction, isclass

from .core import Try, trace
from ..strings import formatAsLine, format_as_table, format_properties

def getStackTrace(depth: int= 0) -> str:
    return formatStack(inspect.stack()[depth+1:])

def formatStack(stack: list[inspect.FrameInfo]) -> str:
    def getFunc(f: FrameType) -> Callable: return formatAsLine(_findMethod(f))
    return format_as_table(map(lambda f: f"{getFunc(f.frame)}\t@ {f.filename}:{f.lineno}", stack))

def getMyCaller() -> Any:
    """Returns the caller of the method that called getMyCaller."""
    if not (frame := Try(sys._getframe, 3)): return None

    code, fLocals = frame.f_code, frame.f_locals

    # Try to get callable for the given code object in the frame
    if code.co_varnames:
        candidate = fLocals.get(code.co_varnames[0])  # Assumes the first local variable is the method instance (normally)
        method = getattr(candidate, code.co_name, None)
        if ismethod(method) and method.__code__ is code: return method

    return _findMethod(frame)

def _findMethod(frame: FrameType) -> Any:
    from .types import codeToFunction

    code = frame.f_code
    def findRoutine(objs: Iterable[Any], code: CodeType, filter: Callable[Any, bool]= None) -> Any:
        if filter is None: filter= (lambda obj: ismethod(obj) or isfunction(obj))
        return next((obj for obj in objs if filter(obj) and obj.__code__ is code), None)

    # Fallback 1: Search in globals of the caller
    found= findRoutine(frame.f_globals.values(), code)

    # Search reference chains in reverse code <- function <- method
    found= found or findRoutine(gc.get_referrers(code), code, isfunction)
    if found: return findRoutine(gc.get_referrers(found), code, ismethod) or found

    trace << f"[Warn ] Function not found returning anonymous function: \n{format_properties(code)}"

    return codeToFunction(code, frame.f_globals)


