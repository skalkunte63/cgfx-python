import msvcrt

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

    def __init__(m): m._buffer = []; m._pos = 0

    def readline(m) -> str | None:
        """Simple loop to edit the buffer until Enter is pressed."""
        m._buffer.clear(); m._pos = 0
        while True:
            match (key := m._getKey()):
                case m.Keys.ENTER: break
                case m.Keys.ESCAPE: m._buffer.clear(); break
                case m.Keys.HOME: m.Pos= 0
                case m.Keys.END: m.Pos= len(m._buffer)
                case m.Keys.LEFT: m.Pos-= (m.Pos > 0)
                case m.Keys.RIGHT: m.Pos+= m.Pos < len(m._buffer)
                case m.Keys.DELETE if m.Pos < len(m._buffer): m._buffer.pop(m.Pos); m.Pos= None
                case m.Keys.BACKSPACE if len(m._buffer) > 0: m._buffer.pop(m.Pos - 1); m.Pos-= 1
                # TODO: add Keys.UP, Keys.DOWN for command history
                case _ if key[0] >= 32: # Printable characters
                    char = key.decode('ascii', errors='ignore')
                    m._buffer.insert(m.Pos, char)
                    m.Pos += 1
        print()
        return m.buffer or None

    @property
    def Pos(m) -> int: return m._pos

    @Pos.setter
    def Pos(m, value: int):
        m.__redrawAt(value) # TODO: Coerce to valid positions

    def __redrawAt(m, pos: int = None):
        pos= m.Pos if pos is None else pos
        pos= max(0, min(len(m._buffer), pos))
        left = '\b' * max(m.Pos - pos, 0)
        tail = m.buffer[min(pos, m.Pos):] + ' \b' + '\b' * (len(m._buffer) - pos)
        print(left + tail, end='', flush=True)
        m._pos = pos

    @property
    def buffer(m): return "".join(m._buffer)

    @staticmethod
    def _getKey() -> bytes:
        """Waits for a keypress and returns the character."""
        return ch if (ch := msvcrt.getch())[0] not in b'\x00\xe0' else (CmdEditor.Keys.ESCAPE + msvcrt.getch())
