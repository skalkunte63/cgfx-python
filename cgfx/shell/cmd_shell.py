import inspect
import os
from functools import reduce
from typing import Iterable, Any

from ..core.core import Try
from ..core.errors import errors
from ..core.types import asType
from ..iterables import unique
from .cmd_args import CmdArgs
from .cmd_editor import CmdEditor
from .console import cout, chout


# TODO: Move to tracing
# def outputDebugString(s: str):
#     ctypes.windll.kernel32.OutputDebugStringW(s)


# noinspection PyStatementEffect
class CommandShell:
    """
    Base class for specialized shell classes.
    Discovers methods ending in 'Cmd' that accept a CmdArgs object.
    """

    def __init__(m) -> None:
        m._commands = m.__get_commands()
        m._name = type(m).__name__.removesuffix("Shell")
        m._consoleIn = CmdEditor()
        m._consoleIn.History = Try(m._load_history, onErr=lambda err: [])

    @property
    def Name(m) -> str: return m._name

    @property
    def Commands(m) -> dict: return m._commands


    def Run(m, cmdNameOrArgs: str | CmdArgs, *args: str) -> Exception | None:
        if not (cmdArgs:= asType[CmdArgs](cmdNameOrArgs)):
            cmdArgs = CmdArgs.Parse(cmdNameOrArgs, ["q", m.Name, *m._commands.keys()])
            if args: cmdArgs = CmdArgs(cmdArgs.Name, [*args])

        results = (m.RunCommand(cmd) for cmd in m.GetCommands(m.Name, cmdArgs))
        return reduce(lambda a, b: b, results)

    def RunCommand(m, cmd: CmdArgs) -> Exception | None:

        def onError(err: Exception) -> Exception: cout << f"\033[1;31mError\033[0m: {errors.format(err)}"; return err

        action = m.Commands.get(cmd.Name, None)
        if (action): return asType[Exception](Try(action, cmd, onErr=onError));
        if (cmd.Name): cout << f"Command not found: {cmd.Name}"
        m.ShowHelp()

    def ShowHelp(m):
        cout << f"Commands: {', '.join(m.Commands.keys())}"

    def GetCommands(m, shellName: str, cmdArgs: CmdArgs) -> Iterable[CmdArgs]:
        """
        Yields CmdArgs objects, prompting for input if the initial command is empty
        or matches the shell name.
        """
        if cmdArgs.Name == shellName:
            cmdArgs = CmdArgs.Parse(cmdArgs[0, ""], [*m._commands.keys()], [*cmdArgs][1:])

        prompted = not cmdArgs.Name
        configMode = "dev" # placeholder for Cgfx.sys.ConfigMode

        yield cmdArgs

        while prompted:
            chout << f"[{configMode}] \033[1;32m{shellName}>>\033[0m " # noqa
            cmdArgs = CmdArgs.Parse(m._consoleIn.readline(), ["q", *m._commands.keys()])
            if cmdArgs.Name == "q": break
            Try(m._save_history, onErr=errors.Ignore)
            yield cmdArgs

    def _load_history(m):
        historyFile = os.path.join(os.path.expanduser("~"), ".sh_history")
        if not os.path.exists(historyFile): return []
        with open(historyFile, "r") as f: return [line.strip() for line in f if line.strip()]

    def _save_history(m):
        historyFile = os.path.join(os.path.expanduser("~"), ".sh_history")
        with open(historyFile, "w") as f: f.write("\n".join(m._consoleIn.History) + "\n")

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
