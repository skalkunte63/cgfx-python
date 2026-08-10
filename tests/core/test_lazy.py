import unittest
import sys

from cgfx.core.lazy import Lazy, lazyinit
from cgfx.core.types import asType
from cgfx.core.errors import errors
from cgfx.core.ustr import ustr
from cgfx.iterables import distinct, first
from cgfx.core.types import defaultOf

class TestLazy(unittest.TestCase):
    def test_lazy_initialization(self):
        call_count = 0
        def factory() -> ustr:
            nonlocal call_count
            call_count += 1
            return ustr("initialized")
        
        lazy_ustr = Lazy(factory)
        self.assertTrue(isinstance(lazy_ustr, Lazy))
        self.assertTrue(issubclass(type(lazy_ustr), Lazy))
        self.assertTrue(type(lazy_ustr) is Lazy[ustr], f"type(lazy_ustr) is {type(lazy_ustr)} and not {Lazy[ustr]}")
        self.assertTrue(type(lazy_ustr) is not Lazy[str])
        self.assertIs(asType[Lazy[ustr]](lazy_ustr), lazy_ustr)
        self.assertIs(asType[Lazy](lazy_ustr), lazy_ustr)

        self.assertEqual(call_count, 0)
        self.assertEqual(lazy_ustr.value, "initialized")
        self.assertEqual(call_count, 1)
        self.assertEqual(lazy_ustr.value, "initialized")
        self.assertEqual(call_count, 1)

        other_lazy_ustr = Lazy(lazy_ustr)
        self.assertIs(other_lazy_ustr, lazy_ustr)

        with self.assertRaises(TypeError) as cm: cls= Lazy[ustr, complex](lambda: "x")


    def test_lazy_basic(self):
        call_count = 0

        def factory() -> str:
            nonlocal call_count
            call_count += 1
            return "data"

        lazy_get = Lazy(factory, "default")
        self.assertEqual(call_count, 0)
        self.assertEqual(lazy_get(), "data")
        self.assertEqual(call_count, 1)
        self.assertEqual(lazy_get(), "data")
        self.assertEqual(call_count, 1)

    def test_lazy_call(self):
        lazy_val = Lazy[int](lambda: 42)
        self.assertEqual(lazy_val(), 42)

    def test_lazy_invalid_factory(self):
        # Factory with one required argument
        def factory_with_args(x):
            return x
        
        with self.assertRaisesRegex(TypeError, "Lazy factory must be a zero-argument callable"):
            Lazy(factory_with_args)
        
        # Factory with two required arguments
        def factory_with_two_args(x, y):
            return x + y
        
        with self.assertRaisesRegex(TypeError, "Lazy factory must be a zero-argument callable"):
            Lazy(factory_with_two_args)

        # But factory with default arguments should be fine
        def factory_with_defaults(x=1):
            return x
        
        lazy_val = Lazy(factory_with_defaults)
        self.assertEqual(lazy_val(), 1)

    def test_lazy_repr(self):
        lazy_val = Lazy[int](lambda: 10)
        self.assertEqual(repr(lazy_val), "Lazy(None)")
        _ = lazy_val.value
        self.assertEqual(repr(lazy_val), "Lazy(10)")

    def test_lazy_exception_bubbling(self):
        def factory() -> ustr:
            raise RuntimeError("factory failure")
        
        lazy_val = Lazy(factory)
        with self.assertRaises(RuntimeError) as cm: _ = lazy_val.value
        self.assertEqual(str(cm.exception), "factory failure")

        lazy_val = Lazy(factory, ustr("default"), errors.Throw)
        with self.assertRaises(RuntimeError) as cm: _ = lazy_val()
        self.assertEqual(str(cm.exception), "factory failure")

        lazy_val = Lazy(factory, ustr("default"))
        self.assertEqual(lazy_val(), ustr("default"))

        lazy_val = Lazy(factory, ustr("default"), errors.Ignore)
        self.assertEqual(lazy_val(), ustr("default"))

        lazy_val = Lazy(factory, onError= errors.Ignore)
        self.assertEqual(lazy_val(), defaultOf[ustr]())


    def test_lazy_recursion(self):
        def recursive_factory(): return lazy_get()

        lazy_get = Lazy(recursive_factory, "default")
        # First call starts factory -> calls lazy_get() recursively -> Tls returns None -> to_lazy returns defValue[0]
        self.assertEqual(lazy_get(), "default")

    def test_lazy_thread_safety(self):
        import threading
        import time
        import atomics

        counter = atomics.atomic(width=8, atype=atomics.INT)
        concurrency = atomics.atomic(width=8, atype=atomics.INT)
        mask = atomics.atomic(width=8, atype=atomics.INT)

        def factory():
            try:
                n = counter.fetch_inc() + 1
                time.sleep(0.01)
                ccy = concurrency.fetch_inc()
                mask.bin_fetch_or(1 << ccy)
                time.sleep(0.001)
                return ustr(f"data-{n}")
            finally:
                concurrency.fetch_dec()

        lazy_get = Lazy(factory, "default")

        thread_count = 10
        results = []

        def thread_func():
            results.append(lazy_get())

        threads = [threading.Thread(target=thread_func) for _ in range(thread_count)]
        for t in threads: t.start()
        for t in threads: t.join()

        self.assertEqual(len(results), thread_count)
        self.assertEqual(len([*distinct(results)]), 1)
        self.assertTrue(first(results).startswith("data-"))
        self.assertEqual(concurrency.load(), 0)
        self.assertGreater(mask.load(), 1)
        self.assertGreaterEqual(mask.load(), (1 << (thread_count//2)) - 1)

    def test_lazy_decorator_basic(self):
        call_count = 0
        @lazyinit
        def my_func() -> complex:
            nonlocal call_count
            call_count += 1
            return 1 + 2j
        
        self.assertEqual(call_count, 0)
        self.assertEqual(my_func(), 1+2j)
        self.assertEqual(call_count, 1)
        self.assertEqual(my_func(), 1+2j)
        self.assertEqual(call_count, 1)

    def test_lazy_decorator_property(self):
        class MyClass:
            def __init__(self):
                self.call_count = 0
            
            @lazyinit
            @property
            def my_prop(self) -> str:
                self.call_count += 1
                return "prop_val"
        
        obj = MyClass()
        self.assertEqual(obj.call_count, 0)
        self.assertEqual(obj.my_prop, "prop_val")
        self.assertEqual(obj.call_count, 1)
        self.assertEqual(obj.my_prop, "prop_val")
        self.assertEqual(obj.call_count, 1)

if __name__ == '__main__':
    unittest.main()
