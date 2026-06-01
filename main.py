from collections import namedtuple
import sys
import os
import inspect
import ctypes
import atomics
from cgfx.shell import CmdArgs, cout, chout, CommandShell
from cgfx.strings import *
from concurrent.futures import ThreadPoolExecutor, Future


# noinspection PyStatementEffect
class MainShell(CommandShell):
    EnvVar = namedtuple("EnvVar", "Name Value")
    Module = namedtuple("Module", "Name Path")

    def clsCmd(m, args: CmdArgs): cout << "\033[H\033[2J"

    def echoCmd(m, args: CmdArgs):
        if ("show" in args.Options): cout << format_properties(args) << "\n"
        cout << ' '.join(args.Positional)

    def envCmd(m, args: CmdArgs):
        cout << format_as_table(m.EnvVar(k, v) for k, v in os.environ.items())

    def modulesCmd(m, args:CmdArgs):
        modules_data = [
            m.Module(ustr(name), getattr(mod, "__file__", "Built-in / Dynamic"))
            for name, mod in sys.modules.items() if mod is not None
        ]
        cout << format_as_table(sorted(modules_data, key=lambda x: x.Name))

    def dumpCmd(m, args: CmdArgs):
        name= args.Positional[0] if args.Positional else "ustr"
        cout << format_as_table(inspect.classify_class_attrs(eval(name)))

    def throwCmd(m, args: CmdArgs):
        raise ValueError("Intentional Failure")

    def atomicsCmd(m, args: CmdArgs):
        a = atomics.atomic(width=4, atype=atomics.INT)
        a.store(10)
        cout << f"Atomic value stored: {a.load()}\n"
        prev = a.exchange(20)
        cout << f"Atomic value exchanged: {prev} -> {a.load()}\n"
        success = a.cmpxchg_strong(20, 30)
        cout << f"Atomic CAS success: {success}, value: {a.load()}\n"

def output_debug_string(s: str):
    ctypes.windll.kernel32.OutputDebugStringW(s)

def main():
    output_debug_string("main starting")
    ctypes.windll.kernel32.SetConsoleTitleW("PyShell v0.0.1")
    shell = MainShell()

    # cout << "PyShell v 0.0.1" << ", ".join(shell.Commands.keys()) << "\n"
    shell.Run(shell.Name, *sys.argv[1:])
    return 0

__exit= main() if __name__ == '__main__' else None

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
