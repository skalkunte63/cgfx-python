import inspect
import sys
import os
import multiprocessing
from collections import namedtuple
from dis import dis
from inspect import classify_class_attrs, Attribute, ismethod, isroutine, isfunction, isclass

import cgfx
from cgfx.shell import CmdArgs, cout, chout, CommandShell
from cgfx.strings import *
from cgfx.core import ustr, getStackTrace
from concurrent.futures import ThreadPoolExecutor, Future

from cgfx.core import trace, types, Try, getMyCaller
from cgfx.core.generics import generictype
from cgfx.core.atomics import Atomic
from cgfx.core.types import getMetaclass, getBases, getInterfaces, asType, getMemberValues, get_args, getHierarchy, defaultOf

Attr = namedtuple("_Attr", "Name Type Value")

trace << "[Warn ] Defining Test[T] class"

@generictype
class Test[T]:
    @generictype
    class _nested[T]:
        def activate(m) -> T:
            result= defaultOf[T]
            trace << f"[Warn ] _nested[{T.__name__}].activate() -> {result}"
            return result

    def __init__(m):
        m.myType= f"MyType: {T}"

    def make(m) -> T:
        trace << f"[Warn ] Test[{T.__name__}].make() called"
        nested_inst = m._nested[T]()
        return nested_inst.activate()

trace << "[Warn ] Defining Test2[S] class"

class Test2[S](Test[S]):
    def __init__(m):
        super().__init__()

    @property
    def ItemType(m) -> str:
        return S.__name__

    def create(m):
        return m.make()

trace << "[Warn ] Test2[S] class DEFINED"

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

def rebase_type(original_cls, new_base):
    """
    Returns a new type with the same name and methods as original_cls,
    but inheriting from new_base instead of original_cls's current bases.
    """
    # Extract the original class's namespace
    # We exclude attributes that are automatically managed by Python for the original class
    excluded = {
        '__dict__', '__weakref__', '__module__', '__doc__',
        '__abstractmethods__', '_abc_impl', '__slots__'
    }

    namespace = {
        name: value
        for name, value in original_cls.__dict__.items()
        if name not in excluded
    }

    # Ensure the module name is preserved
    namespace['__module__'] = original_cls.__module__

    # Create the new class dynamically
    # Use types.new_class to handle metaclass resolution correctly if new_base has one
    import types as py_types
    new_cls = py_types.new_class(
        original_cls.__name__,
        (new_base,),
        exec_body=lambda ns: ns.update(namespace)
    )

    # Fix super() by updating __class__ closure cell if it exists
    for attr in new_cls.__dict__.values():
        if isinstance(attr, py_types.FunctionType):
            if attr.__closure__:
                for cell in attr.__closure__:
                    if cell.cell_contents is original_cls:
                        # cell_contents is read-only in some versions, 
                        # but we can use ctypes or just accept it might be tricky.
                        # Actually, in modern Python (3.7+) we can't easily change cell_contents.
                        # The better way is to recreate the function with a new closure.
                        new_closure = []
                        for c in attr.__closure__:
                            if c.cell_contents is original_cls:
                                # Create a new cell
                                def make_cell(val):
                                    return (lambda: val).__closure__[0]
                                new_closure.append(make_cell(new_cls))
                            else:
                                new_closure.append(c)
                        
                        new_func = py_types.FunctionType(
                            attr.__code__,
                            attr.__globals__,
                            attr.__name__,
                            attr.__defaults__,
                            tuple(new_closure)
                        )
                        new_func.__kwdefaults__ = attr.__kwdefaults__
                        new_func.__annotations__ = attr.__annotations__
                        new_func.__doc__ = attr.__doc__
                        new_func.__module__ = attr.__module__
                        setattr(new_cls, attr.__name__, new_func)
                        break

    return new_cls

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
        from cgfx.strings.strings import _nameOf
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
        cout << f"Meta: {getMetaclass(obj)}; Bases: {getHierarchy(obj)}; Interfaces: {getInterfaces(obj)}"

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

    def rebaseCmd(self, args: CmdArgs):
        class Sub(str):
            def __init__(self, value):
                super().__init__()
                # Ensure we can access a method of the base type
                # For str/ustr, casefold() is a good candidate
                self.initial_folded = self.casefold()

            def shout(self):
                return self.upper() + "!"

        NewSub = rebase_type(Sub, ustr)
        instance = NewSub("hello")
        
        cout << f"Original class: {Sub.__name__}({Sub.__bases__[0].__name__})"
        cout << f"Rebased class: {NewSub.__name__}({NewSub.__bases__[0].__name__})"
        cout << f"Instance: {instance} (type: {type(instance)})"
        cout << f"Initial folded (from __init__): {instance.initial_folded}"
        cout << f"Is instance of ustr: {isinstance(instance, ustr)}"
        cout << f"Shout result: {instance.shout()}"
        
        # Verify case-insensitivity from ustr
        cout << f"Instance == 'HELLO': {instance == 'HELLO'}"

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
        from cgfx.strings.strings import _nameOf, formatAsLine as fmt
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
