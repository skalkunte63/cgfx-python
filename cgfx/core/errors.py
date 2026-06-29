import traceback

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
        - err.__caller_stack__: (Optional) A sequence of frame-like objects used to augment 
          the native traceback. Each object must have `filename`, `lineno`, and `function` attributes.
          The sequence is expected to be ordered from newest frame to oldest frame 
          (matching the default output of `inspect.stack()`).
        """
        header = f"{type(err).__name__}: {err}"
        
        # Native frames (Oldest to Newest) -> reversed to (Newest to Oldest)
        frames = list(reversed(traceback.extract_tb(err.__traceback__)))
        
        # Caller stack (Newest to Oldest)
        caller_stack = getattr(err, "__caller_stack__", [])
        caller_frames = (traceback.FrameSummary(f.filename, f.lineno, f.function) for f in caller_stack)
        
        # Filter duplicates using FrameSummary equality and merge
        frames.extend(f for f in caller_frames if f not in frames)

        stack = (f"   at {f.name} in {f.filename}:line {f.lineno}" for f in frames)
        return "\n".join([header, *stack])



