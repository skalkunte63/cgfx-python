from typing import Any

class CmdArgs:
    def __init__(m, name: str, args: list[str]):
        argv = [a or "" for a in args]

        m._name = (name or "").lower()
        m._raw_args = argv
        m._positional = [a for a in argv if not a.startswith("/")]

        options = {}
        for a in argv:
            if a.startswith("/"):
                parts = a[1:].split(":", 1)
                options[parts[0]] = parts[1] if len(parts) > 1 else "\0"
        m._options = options

    @property
    def Name(self):
        return self._name

    @property
    def Options(self):
        return self._options

    @property
    def Positional(self):
        return self._positional

    def __getitem__(m, key):
        if isinstance(key, tuple):
            idx, default = key
            val = m._positional[idx] if 0 <= idx < len(m._positional) else default
            if isinstance(default, int) and not isinstance(val, int):
                try:
                    return int(val)
                except:
                    return default
            return val
        return m._positional[key] if 0 <= key < len(m._positional) else ""

    def __iter__(m):
        return iter(m._raw_args)

    def __lshift__(m, other):
        print(other)
        return m

    def HasOption(m, name: str) -> bool:
        return sum(1 for k in m._options if name.startswith(k)) == 1

    def GetOption(m, name: str, defValue: object = None) -> int | Any:
        matches = sorted([(k, v) for k, v in m._options.items() if name.startswith(k)], key=lambda x: x[0],
                         reverse=True)
        if not matches: return defValue
        val = matches[0][1]
        if isinstance(defValue, int) and not isinstance(val, int):
            try:
                return int(val)
            except:
                return defValue
        return val

    @staticmethod
    def Parse(s: str, commands: list[str], args: list[str] = None) -> CmdArgs:
        tokens = list(CmdArgs._get_fields(CmdArgs._delimit_args(s), '\0'))
        name = tokens[0] if tokens else ""
        matches = sorted([c for c in commands if c.startswith(name)], key=len)[:2]

        cmd_name = matches[0] if len(matches) == 1 else name
        return CmdArgs(cmd_name, tokens[1:] + (args or []))

    @staticmethod
    def _delimit_args(s: str) -> str:
        in_quote, in_arg, argc = False, False, 0
        result = []

        for i, ch in enumerate(s):
            next_ch = s[i + 1] if (i + 1) < len(s) else '\0'

            if not in_quote and ch.isspace(): in_arg = False; continue
            if not in_arg and (argc := argc + 1) > 1: result.append('\0')

            in_arg = True
            if ch == '"':
                if not in_quote:
                    in_quote = True
                elif next_ch == '"':
                    result.append(s[i + 1])
                else:
                    in_quote = False
                continue

            result.append(ch)

        return "".join(result)

    @staticmethod
    def _get_fields(s: str, delim: str):
        return [f for f in s.split(delim) if f]

    def __str__(self):
        if not self.Name: return ""
        args = [self._quote_arg(self.Name)] + [self._quote_arg(a) for a in self._positional]
        return " ".join(args)

    @staticmethod
    def _quote_arg(arg: str):
        if any(c in arg for c in ' \t\r\n"'):
            return '"' + "".join('\\' + c if c in '\\"' else c for c in arg) + '"'
        return arg
