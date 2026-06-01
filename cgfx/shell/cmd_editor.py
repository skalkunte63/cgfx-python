import msvcrt
from .console import cout, chout

def output_debug_string(s: str):
    import ctypes
    ctypes.windll.kernel32.OutputDebugStringW(s)


# noinspection PyStatementEffect
class CmdEditor:
    class Keys:
        UP = b'\x1bH'
        DOWN = b'\x1bP'
        LEFT = b'\x1bK'
        RIGHT = b'\x1bM'
        ENTER = b'\r'
        BACKSPACE = b'\x08'
        DELETE = b'\x1bS'
        ESCAPE = b'\x1b'
        HOME = b'\x1bG'
        END = b'\x1bO'

    s_max_history_size = 100

    def __init__(m):
        m._buffer = []; m._pos = 0
        m._history = []; m._histIdx= 0

    @property
    def History(m) -> list[str]: return m._history

    @History.setter
    def History(m, value: list[str]):
        m._history.clear(); m._history.extend(value[-m.s_max_history_size:]); m._histIdx= max(len(m._history) - 1, 0)

    def readline(m) -> str | None:
        """Simple loop to edit the buffer until Enter is pressed."""
        m._buffer.clear(); m._pos = 0
        while True:
            match (key := m._getKey()):
                case m.Keys.ENTER: break
                case m.Keys.ESCAPE: m._buffer.clear(); m.Pos= 0
                case m.Keys.HOME: m.Pos= 0
                case m.Keys.END: m.Pos= len(m._buffer)
                case m.Keys.LEFT: m.Pos-= (m.Pos > 0)
                case m.Keys.RIGHT: m.Pos+= m.Pos < len(m._buffer)
                case m.Keys.DELETE if m.Pos < len(m._buffer): m._buffer.pop(m.Pos); m.Pos= None
                case m.Keys.BACKSPACE if len(m._buffer) > 0: m._buffer.pop(m.Pos - 1); m.Pos-= 1

                case m.Keys.UP:
                    if m._history and (m._histIdx > 0 or m.buffer != m._history[m._histIdx]):
                        m._histIdx-= (len(m._buffer) > 0)
                        m.buffer= m._history[m._histIdx]
                case m.Keys.DOWN if m._histIdx < len(m._history)-1: m._histIdx+= 1; m.buffer= m._history[m._histIdx]

                case _ if key[0] >= 32: # Printable characters
                    m._buffer.insert(m.Pos, key.decode('ascii'))
                    m.Pos += 1

        if len(m.buffer):
            if (len(m._history) == m.s_max_history_size): m._history.pop(0); m._histIdx-= (m._histIdx > 0)
            m._history.append(m.buffer)
            if m._histIdx < len(m._history) and m.buffer != m._history[m._histIdx]: m._histIdx = len(m._history) - 1

        cout << ""
        return m.buffer or None

    @property
    def Pos(m) -> int: return m._pos

    @Pos.setter
    def Pos(m, value: int): m.__redrawAt(value)

    def __redrawAt(m, pos: int = None):
        pos= m.Pos if pos is None else pos
        pos= max(0, min(len(m._buffer), pos))
        left = '\b' * max(m.Pos - pos, 0)
        tail = m.buffer[min(pos, m.Pos):] + '\033[K' + '\b' * (len(m._buffer) - pos)
        chout << left + tail
        m._pos = pos

    @property
    def buffer(m): return "".join(m._buffer)

    @buffer.setter
    def buffer(m, value: str):
        m.Pos= 0
        m._buffer.clear(); m._buffer.extend(value)
        m.Pos = len(value)

    @staticmethod
    def _getKey() -> bytes:
        """Waits for a keypress and returns the character."""
        return ch if (ch := msvcrt.getch())[0] not in b'\x00\xe0' else (CmdEditor.Keys.ESCAPE + msvcrt.getch())
