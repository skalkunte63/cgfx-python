import inspect
import sys
import os
import multiprocessing
from collections import namedtuple
from dis import dis
from inspect import classify_class_attrs, Attribute, ismethod, isroutine, isfunction, isclass
from typing import TypeVar, Generic
from types import GenericAlias

import cgfx
from cgfx.shell import CmdArgs, cout, chout, CommandShell
from cgfx.strings import *
from cgfx.core import ustr, getStackTrace
from concurrent.futures import ThreadPoolExecutor, Future

from cgfx.core import trace, types, Try, getMyCaller
from cgfx.core.generics import generictype, get_args
from cgfx.core.atomics import Atomic
from cgfx.core.types import getMetaclass, getBases, getInterfaces, asType, getMemberValues, nameOf, getOuterClass, enumOuterClasses, getHierarchy, defaultOf, typename

Attr = namedtuple("_Attr", "Name Type Value")

def TVar(name: str, bound: type=None, covariant: bool=False, contravariant: bool=False):
    tv = TypeVar(name, bound=bound, covariant=covariant, contravariant=contravariant)

    # Custom equality: compare only __name__
    def _eq(self, other):
        return self.__name__ == other.__name__

    # Custom hash: hash only __name__
    def _hash(self):
        return hash(self.__name__)

    # Bind methods to this instance
    tv.__eq__ = _eq.__get__(tv, TypeVar)
    tv.__hash__ = _hash.__get__(tv, TypeVar)

    return tv


@generictype
class Test[T]:
    @generictype
    class _nested[Q]:
        def activate(m) -> T: return defaultOf[T]()

        class deepest:
            def types(m): return (Q, T)

    def __init__(m): m.myType= f"MyType: {T}"

    def make(m) -> T:
        nested_inst = m._nested[T]()
        return nested_inst.activate()

class Test2[S](Test[S]):
    def __init__(m): super().__init__()

    @property
    def ItemType(m) -> str: return S.__qualname__
    def create(m): return m.make()

class TestUstr(Test2[ustr]):
    def __init__(m): super().__init__()
    def create(m): return m.make()

class Sample[T]:
    def __init__(self, value: T):
        self.value = value

class projectAs[T]:
    def __class_getitem__(cls, item):
        _T= get_args(super().__class_getitem__(item))[0]
        return lambda x: x if isinstance(x, _T) else None

def generic_func(f):
    class factory[T]:
        def __class_getitem__(cls, item):
            _T = get_args(super().__class_getitem__(item))[0]
            return lambda *args, **kwargs: f(_T, *args, **kwargs)

    return factory

@generic_func
def cheek(T: type, x: object):
    return x if isinstance(x, T) else None

class Outer:
    class Inner:
        class Deepest: pass

    def getInner(self):
        return self.Inner()


@generictype
class BaseOuter[T]:
    @generictype
    class BaseNestedInner[U]:
        def get_outer_t_name(self):
            return T.__name__

        def get_inner_u_name(self):
            return U.__name__


@generictype
class NestedOuter[T](BaseOuter[T]):
    @generictype
    class NestedInner[U]:
        def get_outer_t_name(self):
            return T.__name__

        def get_inner_u_name(self):
            return U.__name__

    @classmethod
    def get_t(cls):
        return T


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
        # ttt= Test[complex]()
        # res = ttt.make()
        # cout << f"Make result: {res} (type: {typing.get_args(type(ttt))})"
        #
        # ttType= Test[complex]
        # assert isinstance(ttt, Test)
        # # noinspection PyTypeHints
        # assert isinstance(ttt, Test[complex])
        # assert type(ttt) is Test[complex]
        # # noinspection PyTypeHints
        # assert not isinstance(ttt, Test[ustr])
        #
        # x= make[ustr]()
        # cout << f"Make result: {x} (type: {type(x)})"

        obj= Test2[complex]()

        cout << dumpObj(obj)
        cout << f"Meta: {getMetaclass(obj)}; Bases: {formatAsLine(getHierarchy(obj), " <- ")}; Interfaces: {getInterfaces(obj)}"

        child= obj.create()
        cout << dumpObj(child)
        cout << f"Meta: {getMetaclass(child)}; Bases: {getHierarchy(child)}; Interfaces: {getInterfaces(child)}"

        # from cgfx.core.lazyinit import Lazy
        # obj= Lazy(lambda: 22j)
        # cls= type(obj)
        # cout << f"Lazy result: {obj.value} (type: {type(obj.value)})"
        # assert isinstance(obj, Lazy)
        # # assert cls is Lazy
        # cout << f"get_origin(cls)= {typing.get_origin(cls)}; args= {typing.get_args(cls)}"

    def atomCmd(self, args: CmdArgs):
        a = Atomic[int](10)
        assert isinstance(a, Atomic)
        assert a.value == 10
        assert type(a).__name__ == "Atomic[int]"
        assert type(a).__origin__ == Atomic

        try:
            b = Atomic[list[str]](["a", "b"])
            assert b.value == ["a", "b"]
            #assert type(b).__name__ == "Atomic[list]"
        except Exception as e:
            cout << "BAD"
            return

        cout << "Good"

    def classDef(self):
        class Test3[S](Test[S]):
            def __init__(m):
                super().__init__()

            def create(m):
                return m.make()

    def disCmd(self, args: CmdArgs):
        cout << dis(self.classDef)

    def projectCmd(self, args: CmdArgs):
        val= cheek[ustr](ustr("Sunil"))
        cout << f"Projected value: {val} (type: {type(val)})"

        val= cheek[object]("Sunil")
        cout << f"Projected value: {val} (type: {type(val)})"

    def stackCmd(self, args: CmdArgs):
        # import inspect
        # stack= inspect.stack()
        # lines= map(lambda f: f"{f.function:32} @ {f.filename}:{f.lineno} {f.code_context[0].strip()}", stack)
        depth= args.Options["depth", 0]
        cout << getStackTrace(depth)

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
        from cgfx.strings.strings import formatAsLine as fmt
        name= args.Positional[0] if args.Positional else "ustr"
        if name in sys.modules: exec(f"from {name} import *")

        obj= eval(name)

        cout << f"RESULT -> \033[1;36m{fmt(type(obj))}\033[0m: {fmt(obj)}"
        cout << f"Hierarchy: {fmt(getHierarchy(obj), " <- ")}; Meta: {fmt(getMetaclass(obj))}; Interfaces: {fmt(getInterfaces(obj))}"
        cout << ""

        vals= asType(dict, obj) or types.getMemberValues(obj, all= "all" in args.Options)
        if "funcs" in args.Options:
            vals= {k:v for k,v in vals.items() if inspect.isroutine(v) or isinstance(v, property) }
        cout << format_as_table(Attr(k, fmt(type(v)), v) for k, v in vals.items() if k != "__doc__")

    def throwCmd(m, args: CmdArgs):
        raise ValueError("Intentional Failure")

    def callerCmd(m, args: CmdArgs):
        def local_caller():
            return getMyCaller()
        
        caller = m.test_caller()
        cout << f"Caller of test_caller: {formatAsLine(caller)}\n"
        
        caller = local_caller()
        cout << f"Caller of local_caller: {formatAsLine(caller)}\n"

        #TODO: Use case where getMyCaller uses referrents (and does not work, should find core.Try)
        cout << f"I was called by\n{format_as_table(getMemberValues(getMyCaller(), all= True))}"

    def test_caller(m):
        return getMyCaller()

# Obsolete metaclass to realize generic type instances as full types derived from the generic super class.
# class ___generic_subclass(ABCMeta):
#     def __getitem__(cls, typeArgs: type | tuple[type, ...]) -> type: return realizeGeneric(cls, typeArgs)
#
#     @classmethod
#     def __prepare__(meta, name, bases, **kw) -> dict[str, Any]: return super().__prepare__(name, bases, **kw)
#     def __new__(meta, name, bases, namespace, /, **kwargs): return super().__new__(meta, name, bases, namespace, **kwargs)
#     def __init__(meta, *args, **kwargs): super().__init__(meta)
#     def __init_subclass__(meta, **kwargs): super().__init_subclass__(kwargs)
#     def __subclasscheck__(meta, subclass) -> bool: return super().__subclasscheck__(subclass)
#     def __instancecheck__(meta, instance: Any) -> bool: return super().__instancecheck__(instance)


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
