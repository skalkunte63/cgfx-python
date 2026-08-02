import inspect
from textwrap import indent

from .stacks import formatStack


class errors:
    @staticmethod
    def Ignore(err: Exception) -> bool: return True

    @staticmethod
    def Throw(err: Exception) -> bool: raise err

    @staticmethod
    def format(err: Exception) -> str:
        """
        Formats an exception into a C#-style string: "Type: Message" followed by the call stack.
        The call stack is ordered from innermost frame to outermost.
        
        Assumptions:
        - err: An Exception instance.
        - err.__caller_stack__: (Optional) A sequence of FrameInfo objects used to augment
          the native traceback. Each object must have `filename`, `lineno`, and `function` attributes.
          The sequence is expected to be ordered from newest frame (top of stack) to oldest frame
          (matching the default output of `inspect.stack()`).
        """
        inner= inspect.getinnerframes(err.__traceback__); inner.reverse()
        frames = inner + getattr(err, "__caller_stack__", [])
        str= f"{type(err).__name__}: {err}\n{indent(formatStack(frames), "  at ")}\n"

        if getattr(err, "__cause__", None): str += indent(f"\nCaused by: {errors.format(err.__cause__)}", "    ")

        return str



