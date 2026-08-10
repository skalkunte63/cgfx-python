from collections import namedtuple
from typing import Any, Iterable, Sequence
from ..iterables import unique, first
from ..core.ustr import ustr
from ..core.core import Try
from ..core.errors import errors
from ..core.types import asType

class CmdArgs(Iterable[str]):
    __slots__ = ("_name", "_raw_args", "_positional", "_options", "__weakref__")

    def __init__(m, name: str, args: list[str]) -> None:
        argv = [a or "" for a in args]

        m._name = ustr(name or "")
        m._raw_args = argv
        m._positional = tuple(a for a in argv if not a.startswith("/"))
        m._options = CmdArgs._Options(argv)

    @property
    def Name(m) -> ustr: return m._name

    @property
    def Options(m) -> _Options: return m._options

    @property
    def Positional(m) -> Sequence[str]: return m._positional

    def __getitem__(m, key: int | slice | tuple[int, Any]) -> Any:
        if isinstance(key, tuple):
            idx, default = key
            val = Try(lambda: m._positional[idx], onErr=lambda _: default)
            return m._projectAs(val, default)

        return m._positional[key]

    def __iter__(m) -> Iterable[str]: return iter(m._raw_args)

    def __len__(m) -> int: return len(m._raw_args)


    @staticmethod
    def Parse(s: str, commands: list[str] = None, args: Iterable[str] = None) -> CmdArgs:
        tokens = list(CmdArgs._get_fields(CmdArgs._delimit_args(s), '\0'))
        name = tokens[0] if tokens else ""
        cmd_name = unique(c for c in (commands or []) if c.startswith(name)) or name
        return CmdArgs(cmd_name, tokens[1:] + list(args or []))

    # TODO: Move to a projection module and refine
    @staticmethod
    def _projectAs(v: Any, def_value: Any) -> Any:
        if v is None or def_value is None: return v
        typ= type(def_value)
        return asType[typ](v) or Try(typ, v, onErr=lambda _: def_value)

    @staticmethod
    def _delimit_args(s: str) -> str:
        in_quote, in_arg, argc = False, False, 0
        result = []

        for i, ch in enumerate(s or ""):
            next_ch = s[i + 1] if (i + 1) < len(s) else '\0'

            if not in_quote and ch.isspace(): in_arg = False; continue
            if not in_arg and (argc := argc + 1) > 1: result.append('\0')

            in_arg = True
            if ch == '"':
                if not in_quote: in_quote = True
                elif next_ch == '"': result.append(s[i + 1])
                else: in_quote = False
                continue

            result.append(ch)

        return "".join(result)

    @staticmethod
    def _get_fields(s: str, delim: str) -> Sequence[str]:
        return tuple(f for f in s.split(delim) if f)

    def __str__(m) -> str: return " ".join([m._quote(m.Name)] + [m._quote(a) for a in m._positional]) if m.Name else ""

    @staticmethod
    def _quote(arg: str) -> str:
        if any(c in arg for c in ' \t\r\n"'):
            return f'"{"".join(f"\\{c}" if c in "\\\"" else c for c in arg)}"'
        return arg

    # Options class -- Provides an immutable view of command-line options
    class _Options:
        Option = namedtuple("Option", "name val", defaults=('\0',))

        def get(m, name: str, def_value: Any = None) -> Any:
            val= first(o.val for o in m._opts if name.startswith(o.name)) or def_value
            return CmdArgs._projectAs(val, def_value)

        def __init__(m, argv: list[str]) -> None:
            opts = (m.Option(*(a[1:].split(":", 1))) for a in argv if a.startswith("/"))
            m._opts = tuple(sorted(opts, key=lambda opt: opt.name, reverse=True))

        def __getitem__(m, key: str | tuple[str, Any]) -> Any:
            return m.get(*(asType[tuple](key) or (key,)))

        def __contains__(m, name: str) -> bool: return any(name.startswith(k.name) for k in m._opts)

        def __str__(m) -> str: return " ".join((f"/{o.name}{':'*('\0' != o.val)}{o.val}" for o in m._opts))
