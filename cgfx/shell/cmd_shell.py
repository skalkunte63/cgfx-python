import ctypes
import inspect

from .cmd_args import CmdArgs
from .cmd_editor import CmdEditor
from typing import Iterable, Any
from ..iterables import unique


# TODO: Move to tracing
# def outputDebugString(s: str):
#     ctypes.windll.kernel32.OutputDebugStringW(s)


class CommandShell:
    """
    Base class for specialized shell classes.
    Discovers methods ending in 'Cmd' that accept a CmdArgs object.
    """

    def __init__(m) -> None:
        m._commands = m.__get_commands()
        m._name = type(m).__name__.removesuffix("Shell")
        m._consoleIn = CmdEditor()

    @property
    def Name(m) -> str: return m._name

    @property
    def Commands(m) -> dict: return m._commands

    def GetCommands(m, shellName: str, cmdArgs: CmdArgs) -> Iterable[CmdArgs]:
        """
        Yields CmdArgs objects, prompting for input if the initial command is empty
        or matches the shell name.
        """
        if cmdArgs.Name == shellName:
            cmdArgs = CmdArgs.Parse(cmdArgs[0], [*m._commands.keys()], [*cmdArgs][1:])

        prompted = not cmdArgs.Name
        configMode = "dev" # placeholder for Cgfx.sys.ConfigMode

        yield cmdArgs

        from cgfx.shell import chout # TODO: Move Console facilities to separate sub module
        while prompted:
            chout << f"\033[1;32m[{configMode}]{shellName}>>\033[0m"
            cmdArgs = CmdArgs.Parse(m._consoleIn.readline(), ["q", *m._commands.keys()])
            if cmdArgs.Name == "q": break
            yield cmdArgs

    def __get_commands(m) -> dict:
        """
        Returns a dictionary where the key is the name of the discovered command
        and the value is the method object. Only methods that accept a single CmdArgs object
        are considered command handlers.
        """
        def _is_valid_cmd(method):
            if not (inspect.ismethod(method) and method.__name__.endswith("Cmd")): return False
            param= unique(inspect.signature(method).parameters.values())
            return param and (param.annotation in (inspect.Parameter.empty, CmdArgs))

        return {name.removesuffix("Cmd"): method for name, method in inspect.getmembers(m, predicate=_is_valid_cmd)}
