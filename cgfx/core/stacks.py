import sys
import gc
from typing import Any
from collections.abc import Iterable, Callable
from _types import CodeType
from inspect import ismethod, isroutine, isfunction, isclass

from .core import Try, trace

def getMyCaller() -> Any:
    """Returns the caller of the method that called getMyCaller."""
    from ..strings import format_properties
    from .types import codeToFunction

    if not (frame := Try(sys._getframe, 3)): return None

    code, fLocals = frame.f_code, frame.f_locals

    def findRoutine(objs: Iterable[Any], code: CodeType, filter: Callable[Any, bool]= None) -> Any:
        if filter is None: filter= (lambda obj: ismethod(obj) or isfunction(obj))
        return next((obj for obj in objs if filter(obj) and obj.__code__ is code), None)

    # trace << format_properties(code)
    # Try to get callable for the given code object in the frame
    if code.co_varnames:
        candidate = fLocals.get(code.co_varnames[0]) # Assumes the first local variable is the method instance (normally)
        method = getattr(candidate, code.co_name, None)
        if ismethod(method) and method.__code__ is code: return method

    # Fallback 1: Search in globals of the caller
    found= findRoutine(frame.f_globals.values(), code)

    trace << f"[Warn ] Searching for Callable: \n{format_properties(code)}"
    # Search reference chains in reverse code <- function <- method
    found= found or findRoutine(gc.get_referrers(code), code, isfunction)
    if found: found= findRoutine(gc.get_referrers(found), code, ismethod) or found

    return found or codeToFunction(code, frame.f_globals)
