import typing
import sys
import os
import multiprocessing
import ctypes
from typing import Any, TypeVar, Iterable, reveal_type
from collections import namedtuple
from inspect import classify_class_attrs, Attribute, ismethod, isroutine, isfunction, isclass

import cgfx
from cgfx.shell import CmdArgs, cout, chout, CommandShell
from cgfx.strings import *
from cgfx.core import ustr
from concurrent.futures import ThreadPoolExecutor, Future

from cgfx.core import trace, types, generic_subclass, Try, getMyCaller
from cgfx.core.atomics import Atomic
from cgfx.iterables import flatmap
from cgfx.core.types import getMetaclass, getBases, getInterfaces, asType, getMemberValues

Attr = namedtuple("_Attr", "Name Type Value")

# T= TypeVar("T")

class Test[T](metaclass=generic_subclass):
    class _nested[S]:
        def __init__(m):
            pass

        def activate(m) -> T:
            # noinspection PyUnresolvedReferences
            return typing.get_args(m.__orig_class__)[0]()

    def __init__(m):
        trace << f"Test.__init__ {T.evaluate_bound}"
        pass

    # def __class_getitem__(cls, typeArgs: type): return types.realizeGeneric(cls, typeArgs)

    def make(m) -> T:
        bounds= tuple(rrr.evaluate_bound for rrr in tuple(flatmap(type(m).__type_params__)))

        trace << f"type(m).__type_params__ {bounds}"
        nested_inst = m._nested[type(m).origin]()
        return nested_inst.activate()


# noinspection PyStatementEffect
class MainShell(CommandShell):
    EnvVar = namedtuple("EnvVar", "Name Value")
    Module = namedtuple("Module", "Name Path")

    @staticmethod
    def classify(obj) -> list[Attribute]:
        if isclass(obj): return classify_class_attrs(obj)
        
        if not hasattr(obj, '__dict__'): return []
        
        definingClass = type(obj).__name__
        return [
            Attribute(name, 'method' if isroutine(value) else 'data', definingClass, value)
            for name, value in obj.__dict__.items()
        ]

    def gcCmd(self, args: CmdArgs):
        o= ustr("Sunil")
        cout << f"Size of {type(o)} is {types.calcSizeof(o)}"
        o= Atomic[int](3)
        cout << f"Size of {type(o)} is {types.calcSizeof(o)}"
        o= Atomic[complex](2 + 1j)
        cout << f"Size of {type(o)} is {types.calcSizeof(o)}"
        o= object()
        cout << f"Size of {type(o)} is {types.calcSizeof(o)}"
        o= 35
        cout << f"Size of {type(o)} is {types.calcSizeof(o)} (sys: {sys.getsizeof(o)})"
        o= self.EnvVar("A", "B")
        cout << f"Size of {type(o)} is {types.calcSizeof(o)}"
        o= cgfx.core.Lazy[int](lambda: 22)
        cout << f"Size of {type(o)} is {types.calcSizeof(o, trace.write)} -> {o.value}"
        cout << f"Size of {type(o)} after is {types.calcSizeof(o, trace.write)}"

        o= cgfx.core.Lazy(lambda: 22.5+2j, 0+0j)
        cout << f"Size of {type(o)} is {types.calcSizeof(o, trace.write)} -> {o.value}"
        cout << f"Size of {type(o)} after is {types.calcSizeof(o, trace.write)}"

        o= cgfx.core.collections.ConcurrentDict[str, int]()
        cout << f"Size of {type(o)} is {types.calcSizeof(o)}"

        # import gc
        # gc.collect()

    def genericsCmd(self, args: CmdArgs):
        from cgfx.core.generics import type_cache
        cout << format_as_table(type_cache)

    def testCmd(self, args: CmdArgs):
        ttt= Test[complex]()
        res = ttt.make()
        cout << f"Make result: {res} (type: {typing.get_args(type(ttt))})"

        ttType= Test[complex]
        assert isinstance(ttt, Test)
        # noinspection PyTypeHints
        assert isinstance(ttt, Test[complex])
        assert type(ttt) is Test[complex]
        # noinspection PyTypeHints
        assert not isinstance(ttt, Test[ustr])

        # from cgfx.core.lazyinit import Lazy
        # obj= Lazy(lambda: 22j)
        # cls= type(obj)
        # cout << f"Lazy result: {obj.value} (type: {type(obj.value)})"
        # assert isinstance(obj, Lazy)
        # # assert cls is Lazy
        # cout << f"get_origin(cls)= {typing.get_origin(cls)}; args= {typing.get_args(cls)}"


    def mpqCmd(self, args: CmdArgs):
        q= multiprocessing.Queue()
        f: Future[int]= ThreadPoolExecutor(max_workers=1).submit(q.get)
        f.add_done_callback(lambda t: cout << f.result())
        q.put(1)
        q.put(2)
        # res= f.result()
        # cout << res

    def clsCmd(m, args: CmdArgs): cout << "\033[H\033[2J"

    def traceCmd(m, args: CmdArgs):
        cnt= args[0, 10]
        for i in range(cnt): trace << f"[Warn ] Trace {i}"

    def echoCmd(m, args: CmdArgs):
        if ("show" in args.Options): cout << format_properties(args) << "\n"
        v= ustr.Empty
        cout << v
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
        # cout << format_as_table(inspect.classify_class_attrs(eval(name)))
        if name in sys.modules: exec(f"from {name} import *")
        cout << format_as_table(m.classify(eval(name)))

    def attributesCmd(m, args: CmdArgs):
        name= args.Positional[0] if args.Positional else "ustr"
        if name in sys.modules: exec(f"from {name} import *")

        obj= eval(name)

        vals= asType(dict, obj) or types.getMemberValues(obj, all= "all" in args.Options)
        cout << format_as_table(Attr(k, type(v).__name__, v) for k, v in vals.items())
        cout << f"Meta: {getMetaclass(obj)}; Bases: {getBases(obj)}; Interfaces: {getInterfaces(obj)}"

    def throwCmd(m, args: CmdArgs):
        raise ValueError("Intentional Failure")

    def callerCmd(m, args: CmdArgs):
        def local_caller():
            return getMyCaller()
        
        caller = m.test_caller()
        cout << f"Caller of test_caller: {to_single_string(caller)}\n"
        
        caller = local_caller()
        cout << f"Caller of local_caller: {to_single_string(caller)}\n"

        #TODO: Use case where getMyCaller uses referrents (and does not work, should find core.Try)
        cout << f"I was called by\n{format_as_table(getMemberValues(getMyCaller(), all= True))}"

    def test_caller(m):
        return getMyCaller()

import sys
import ctypes

def enable_ansi_escape_sequences():
    """Enables Virtual Terminal Processing in the Windows Console."""
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        # STD_OUTPUT_HANDLE = -11
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)

def main():
    enable_ansi_escape_sequences()
    gil = "" if sys._is_gil_enabled() else " (free-threaded)"
    ctypes.windll.kernel32.SetConsoleTitleW(f"PyShell v0.0.1 - {sys.platform}{gil}")
    shell = MainShell()
    shell.Run(shell.Name, *sys.argv[1:])
    return 0

__exit= main() if __name__ == '__main__' else None

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
