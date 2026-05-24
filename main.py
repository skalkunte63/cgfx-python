from collections import namedtuple
import sys
import ctypes
from cgfx.shell import CmdArgs, CmdEditor, cout, chout, CommandShell
from cgfx.strings import *
from cgfx.strings import ustr
from cgfx.iterables import unique


class MainShell(CommandShell):
    def clsCmd(m, args: CmdArgs):
        cout << "\033[H\033[2J"

    def echoCmd(m, args: CmdArgs):
        cout << args

    def RunCommand(m, args: CmdArgs | str):
        ca = CmdArgs.Parse(args or "") if not args or isinstance(args, str) else args
        if (cmd := m.Commands.get(ca.Name, None)): cmd(ca)

def output_debug_string(s: str):
    ctypes.windll.kernel32.OutputDebugStringW(s)

def main():
    output_debug_string("main starting")
    shell = MainShell()
    # cout << f"Discovered commands: {', '.join(shell.Commands.keys())}"
    cout << "Shell v 0.0.1"
    formatted= format_properties(shell)
    cout << formatted << "\n"


    cmds= [ *shell.GetCommands("main", CmdArgs.Parse("main")) ]
    cout << f"Count: {len(cmds)}"
    cout << format_as_table(cmds)



    # ca= CmdArgs.Parse('', ['test', 'hello', 'world'])
    # cout << format_properties(ca)

    chout << "\033[1;32mcmd>\033[0m "
    cmd= CmdEditor().readline()
    cout << cmd
    # ca = CmdArgs.Parse(cmd)
    shell.RunCommand(cmd)


    # modules_data = [
    #     namedtuple("Module", "Name Path")(name, getattr(mod, "__file__", "Built-in / Dynamic"))
    #     for name, mod in sys.modules.items() if mod is not None
    # ]
    # cout << format_as_table(modules_data)
    return 0

__exit= main() if __name__ == '__main__' else None

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
