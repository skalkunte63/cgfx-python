from typing import Any, Iterable
from cgfx.strings import ustr
from cgfx.iterables import unique
from ..core import Try, errors, asType

class CmdArgs(Iterable[str]):
    class _Options:
        def __init__(m, argv: list[str]) -> None:
            options = {
                parts[0]: (parts[1] if len(parts) > 1 else "\0")
                for a in argv if a.startswith("/")
                for parts in [a[1:].split(":", 1)]
            }
            m._options = options

        def __getitem__(m, key: str | tuple[str, Any]) -> Any:
            return m._get_option(*key) if isinstance(key, tuple) else m._get_option(key)

        def get(m, name: str, def_value: Any = None) -> Any:
            return m._get_option(name, def_value)

        def __contains__(m, name: str) -> bool:
            return any(name.startswith(k) for k in m._options)

        def _get_option(m, name: str, def_value: Any = None) -> Any:
            matches = sorted(
                ((k, v) for k, v in m._options.items() if name.startswith(k)),
                key=lambda x: x[0],
                reverse=True
            )
            if not matches: return def_value

            val = matches[0][1]
            if def_value is not None and not isinstance(val, type(def_value)):
                return Try(lambda: type(def_value)(val), onErr=lambda _: def_value)
            return val


    def __init__(m, name: str, args: list[str]) -> None:
        argv = [a or "" for a in args]

        m._name = ustr(name or "")
        m._raw_args = argv
        m._positional = [a for a in argv if not a.startswith("/")]
        m._options = CmdArgs._Options(argv)

    @property
    def Name(m) -> ustr: return m._name

    @property
    def Options(m) -> _Options: return m._options

    @property
    def Positional(m) -> list[str]: return m._positional

    def __getitem__(m, key: int | slice | tuple[int, Any]) -> Any:
        if isinstance(key, tuple):
            idx, default = key
            val = Try(lambda: m._positional[idx], onErr=lambda _: default)

            if default is not None and not isinstance(val, type(default)):
                return Try(lambda: type(default)(val), onErr=lambda _: default)
            return val

        return m._positional[key]

    def __iter__(m) -> Iterable[str]: return iter(m._raw_args)

    def __len__(m) -> int: return len(m._raw_args)


    @staticmethod
    def Parse(s: str, commands: list[str] = None, args: Iterable[str] = None) -> "CmdArgs":
        tokens = list(CmdArgs._get_fields(CmdArgs._delimit_args(s), '\0'))
        name = tokens[0] if tokens else ""
        cmd_name = unique(c for c in (commands or []) if c.startswith(name)) or name
        return CmdArgs(cmd_name, tokens[1:] + list(args or []))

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
    def _get_fields(s: str, delim: str) -> list[str]:
        return [f for f in s.split(delim) if f]

    def __str__(m) -> str: return " ".join([m._quote(m.Name)] + [m._quote(a) for a in m._positional]) if m.Name else ""

    @staticmethod
    def _quote(arg: str) -> str:
        if any(c in arg for c in ' \t\r\n"'):
            return f'"{"".join(f"\\{c}" if c in "\\\"" else c for c in arg)}"'
        return arg
