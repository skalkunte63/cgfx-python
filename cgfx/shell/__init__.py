from .cmd_args import CmdArgs
from .cmd_editor import CmdEditor

class ConsoleOut:
    def __init__(m):
        m.buffer = []

    def __lshift__(m, value):
        print(value, flush=True)
        return m

    def __str__(m):
        return ''.join(map(str, m.buffer))

cout= ConsoleOut()
