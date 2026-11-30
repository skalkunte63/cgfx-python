import inspect
import importlib
import importlib.metadata as meta
import sys
import ctypes
import os
import multiprocessing
import threading
from builtins import isinstance as istype
from collections import namedtuple
from dis import dis
from inspect import classify_class_attrs, Attribute, ismethod, isroutine, isfunction, isclass
from typing import TypeVar, Generic

import cgfx
from cgfx.shell import CmdArgs, cout, chout, CommandShell
from cgfx.strings import *
from cgfx.core.ustr import ustr
from cgfx.core.stacks import getStackTrace
from concurrent.futures import ThreadPoolExecutor, Future

from cgfx.core import trace, Try
from cgfx.core.stacks import getMyCaller
from cgfx.core import types as core_types
from cgfx.core.generics import generic, get_args
from cgfx.core.atomics import Atomic
from cgfx.core.types import getMetaclass, getBases, getInterfaces, asType, getMemberValues, nameOf, getOuterClass, enumOuterClasses, getHierarchy, defaultOf, typename
from cgfx.core.collections import Map

Attr = namedtuple("_Attr", "Name Type Value")

@generic
class Test[T]:
    @generic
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

@generic
def cheeky[S, T](x:S):
    if not istype(x, S): return None
    trace << f"cheeky: {x} for types: {S} and {T}"
    return x

@generic
def As[T](obj: Any) -> T | None:
    return obj if istype(obj, T) else None

class Outer:
    class Inner:
        class Deepest: pass

    def getInner(self):
        return self.Inner()


@generic
class BaseOuter[T]:
    @generic
    class BaseNestedInner[U]:
        def get_outer_t_name(self):
            return T.__name__

        def get_inner_u_name(self):
            return U.__name__


@generic
class NestedOuter[T](BaseOuter[T]):
    @generic
    class NestedInner[U]:
        def get_outer_t_name(self):
            return T.__name__

        def get_inner_u_name(self):
            return U.__name__

    @classmethod
    def get_t(cls):
        return T

class MyKey:
    def __init__(self, value: TypeVar):
        self.value = value

# noinspection PyStatementEffect
class MainShell(CommandShell):
    EnvVar = namedtuple("EnvVar", "Name Value")
    Module = namedtuple("Module", "Name Path")

    def gcCmd(self, args: CmdArgs):
        N= 5
        TZ= ctypes.py_object
        LPTZ= type(ctypes.pointer(TZ()))
        c_arr= (TZ*N)()
        default = ustr('xxx')# TZ(None)
        for i in range(c_arr._length_):
            c_arr[i] = TZ(default)

        assert c_arr[0] is default
        # assert c_arr[1] is default
        cout << f"Ref Count: {sys.getrefcount(default)}"

        ptr= ctypes.cast(ctypes.byref(c_arr, 2 * ctypes.sizeof(TZ)), LPTZ)
        atom= Atomic(ptr); atom.swap(ustr('yyy'))
        cout << [*c_arr] #cout << [c_arr[2]] #
        cout <<f"\n---------PTR---------\n{dumpObj(ptr)}"
        cout <<f"\n---------ARR---------\n{dumpObj(c_arr)}"
        cout <<f"\n---------ITEM---------\n{dumpObj(c_arr[0])}"
        cout <<f"\n---------ATOM---------\n{dumpObj(atom)}"

        #atom= None
        #uint= ctypes.addressof(ptr.contents) + ctypes.sizeof(TZ)
        #next= ctypes.cast(ctypes.addressof(ptr.contents) + ctypes.sizeof(TZ), LPTZ)

        sz= ctypes.sizeof(ptr._type_)
        next= ctypes.cast(ctypes.byref(ptr.contents, sz), LPTZ)
        atom= Atomic(next); atom.swap(ustr('99'))
        cout << [*c_arr] #cout << [c_arr[2], c_arr[3]] # cout << [*c_arr]
        #cout << [*c_arr]
        for i in range(c_arr._length_): c_arr[i] = None
        cout << [*c_arr] #cout << [c_arr[2], c_arr[3]] # cout << [*c_arr]
        cout << f"Ref Count: {sys.getrefcount(default)} Default: '{default}'"
        c_arr= None
        cout << f"Ref Count: {sys.getrefcount(default)} Default: '{default}'"
        # import gc
        # gc.collect()

    def sizeCmd(self, args: CmdArgs):
        o= ustr("Sunil")
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)}"
        o= Atomic[int](3)
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)}"
        o= Atomic[complex](2 + 1j)
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)}"
        o= object()
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)}"
        o= 35
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)} (sys: {sys.getsizeof(o)})"
        o= self.EnvVar("A", "B")
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)}"
        o= cgfx.core.lazy.Lazy[int](lambda: 22)
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o, trace.write)} -> {o.value}"
        cout << f"Size of {type(o)} after is {core_types.calcSizeof(o, trace.write)}"

        o= cgfx.core.lazy.Lazy(lambda: 22.5+2j, 0+0j)
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o, trace.write)} -> {o.value}"
        cout << f"Size of {type(o)} after is {core_types.calcSizeof(o, trace.write)}"

        o= cgfx.core.collections.ConcurrentMap[str, int]()
        cout << f"Size of {type(o)} is {core_types.calcSizeof(o)}"


    def arrayCmd(self, args: CmdArgs):
        from cgfx.core.atomics import AtomicArray
        arr= AtomicArray[MyKey](10)
        obj= MyKey(TypeVar('Z'))
        arr[0]= obj
        cout << f"Size of {type(arr)} is {core_types.calcSizeof(arr)}"
        cout << f"Refs {sys.getrefcount(arr[0])}"
        #cout << f"Refs {sys.getrefcount(arr[0])}; obj refs:{sys.getrefcount(obj)}"
        cout << [*arr]

    def genericsCmd(self, args: CmdArgs):
        from cgfx.strings import formatAsLine as fmt
        from cgfx.core.generics import generic_cache
        cout << format_as_table(Attr(k, fmt(type(v)), v) for k, v in generic_cache.items())

    def testCmd(self, args: CmdArgs):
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

    def classDef(self):
        class Test3[S](Test[S]):
            def __init__(m):
                super().__init__()

            def create(m):
                return m.make()

    def beepCmd(self, args: CmdArgs):
        threading.Timer(1.0, lambda: cout << "beep").start()

    def disCmd(self, args: CmdArgs):
        cout << dis(self.classDef)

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

    def debugCmd(m, args: CmdArgs):
        breakpoint()

    def attributesCmd(m, args: CmdArgs):
        from cgfx.strings import formatAsLine as fmt
        name= args.Positional[0] if args.Positional else "ustr"
        if name in sys.modules: exec(f"from {name} import *")

        obj= eval(name)

        cout << f"RESULT -> \033[1;36m{fmt(type(obj))}\033[0m: {fmt(obj)}"
        cout << f"Hierarchy: {fmt(getHierarchy(obj), " <- ")}; Meta: {fmt(getMetaclass(obj))}; Interfaces: {fmt(getInterfaces(obj))}"

        if not isinstance(obj, (str, int, float, bool, type(None),)):
            cout << ""
            vals= asType[dict](obj) or core_types.getMemberValues(obj, all="all" in args.Options)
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


# import sys
# import ctypes

def enable_ansi_escape_sequences():
    """Enables Virtual Terminal Processing in the Windows Console."""
    if sys.platform == "win32":
        kernel32 = ctypes.windll.kernel32
        ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        # STD_OUTPUT_HANDLE = -11
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | ENABLE_VIRTUAL_TERMINAL_PROCESSING)

def main():
    enable_ansi_escape_sequences()
    gil = "" if sys._is_gil_enabled() else " (free-threaded)"
    ctypes.windll.kernel32.SetConsoleTitleW(f"PyShell v0.0.1 - {sys.platform}{gil}")
    shell = MainShell()
    shell.Run(shell.Name, *sys.argv[1:])
    return 0

__exit= main() if __name__ == '__main__' else None

# See PyCharm help at https://www.jetbrains.com/help/pycharm/
