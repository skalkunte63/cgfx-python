from cgfx.shell import CmdArgs, CmdEditor, cout
from cgfx.str_extensions import *

def main():
    ca= CmdArgs.Parse('test -a 1 -b 2 -c 3', ['test', 'hello', 'world'])
    cout << format_as_table([ca, ca, ca])

    print(">>", end='', flush=True)
    cmd= CmdEditor().readline()
    cout << cmd
    cout << format_hex_dump(cmd.encode('utf-8'))
    return 0

__exit= main() if __name__ == '__main__' else None

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
