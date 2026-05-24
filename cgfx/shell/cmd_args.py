from typing import Any, Iterable
from cgfx.strings import ustr
from cgfx.iterables import unique

class CmdArgs(Iterable[str]):
    def __init__(m, name: str, args: list[str]) -> None:
        argv = [a or "" for a in args]

        m._name = ustr(name or "")
        m._raw_args = argv
        m._positional = [a for a in argv if not a.startswith("/")]

        options = {
            parts[0]: (parts[1] if len(parts) > 1 else "\0")
            for a in argv if a.startswith("/")
            for parts in [a[1:].split(":", 1)]
        }
        m._options = options

    @property
    def Name(m) -> ustr: return m._name

    @property
    def Options(m) -> dict[str, str]:return m._options

    @property
    def Positional(m) -> list[str]: return m._positional

    def __getitem__(m, key: int | slice | tuple[int, Any]) -> Any:
        if isinstance(key, tuple):
            idx, default = key
            val = m._positional[idx] if 0 <= idx < len(m._positional) else default
            if isinstance(default, int) and not isinstance(val, int):
                try:
                    return int(val)
                except (ValueError, TypeError):
                    return default
            return val
        return m._positional[key] if 0 <= key < len(m._positional) else ""

    def __iter__(m) -> Iterable[str]:
        return iter(m._raw_args)

    def __len__(m) -> int:
        return len(m._raw_args)

    def __lshift__(m, other: Any) -> "CmdArgs":
        print(other)
        return m

    def HasOption(m, name: str) -> bool:
        return any(name.startswith(k) for k in m._options)

    def GetOption(m, name: str, def_value: Any = None) -> Any:
        matches = sorted(
            ((k, v) for k, v in m._options.items() if name.startswith(k)),
            key=lambda x: x[0],
            reverse=True
        )
        if not matches:
            return def_value

        val = matches[0][1]
        if isinstance(def_value, int) and not isinstance(val, int):
            try:
                return int(val)
            except (ValueError, TypeError):
                return def_value
        return val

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

    def __str__(m) -> str:
        if not m.Name:
            return ""
        args = [m._quote_arg(m.Name)] + [m._quote_arg(a) for a in m._positional]
        return " ".join(args)

    @staticmethod
    def _quote_arg(arg: str) -> str:
        if any(c in arg for c in ' \t\r\n"'):
            return f'"{"".join(f"\\{c}" if c in "\\\"" else c for c in arg)}"'
        return arg
