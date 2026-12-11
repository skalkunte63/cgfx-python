import unittest
from inspect import isfunction

from cgfx.core.generics import generic, generic_cache, get_args
from cgfx.core.types import defaultOf, getMetaclass, getBases, getInterfaces, getOuterClass, getHierarchy
from cgfx.core.collections import ConcurrentQue, ConcurrentMap, Map
from cgfx.strings import formatAsLine as fmt, format_as_table
from cgfx.core import trace

@generic
class SimpleGeneric[T]:
    def get_type_name(self):
        return T.__name__

    # noinspection PyTypeHints
    def is_instance_of_t(self, val):
        return isinstance(val, T)
    
    def get_default(self):
        return defaultOf[T]()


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

@generic
class BaseGeneric[T]:
    def base_method(self):
        return T

class DerivedGeneric[S](BaseGeneric[S]):
    def derived_method(self):
        return S

@generic
class Test[T]:
    @generic
    class _nested[T]:
        def activate(m) -> T: return defaultOf[T]()

    def __init__(m): m.myType= f"MyType: {T}"

    def make(m) -> T:
        nested_inst = m._nested[T]()
        return nested_inst.activate()

class Test2[S](Test[S]):
    def __init__(m): super().__init__()

    @property
    def ItemType(m) -> str: return S.__qualname__
    def create(m): return m.make()



class TestGenerics(unittest.TestCase):
    def test_basic_realization(self):
        int_gen = SimpleGeneric[int]
        str_gen = SimpleGeneric[str]
        
        self.assertNotEqual(int_gen, str_gen)
        self.assertEqual(int_gen.__name__, "SimpleGeneric[int]")
        self.assertEqual(str_gen.__name__, "SimpleGeneric[str]")
        self.assertEqual(int_gen.__origin__, SimpleGeneric)
        # In realizeGeneric: traits = {..., "__args__": args, ...}
        # If args was int, then __args__ is int.
        self.assertEqual(int_gen.__args__, int)

    def test_typevar_propagation(self):
        obj= Test2[complex]()

        fmt(getHierarchy(obj))
        self.assertEqual(fmt(getHierarchy(obj), " <- "), "(Test2[complex] <- Test2 <- Test[complex] <- Test <- Generic <- object)")

        child= obj.create()
        self.assertIs(type(child), complex)
        self.assertEqual(child, 0j)

    def test_type_caching(self):
        self.assertIs(SimpleGeneric[int], SimpleGeneric[int])
        self.assertIs(SimpleGeneric[complex], SimpleGeneric[complex])
        
    def test_closure_amendment_function(self):
        inst = SimpleGeneric[int]()
        self.assertEqual(inst.get_type_name(), "int")
        self.assertTrue(inst.is_instance_of_t(5))
        self.assertFalse(inst.is_instance_of_t("5"))
        self.assertEqual(inst.get_default(), 0)
        
        inst_str = SimpleGeneric[str]()
        self.assertEqual(inst_str.get_type_name(), "str")
        self.assertTrue(inst_str.is_instance_of_t("hello"))
        self.assertEqual(inst_str.get_default(), "")

    def test_nested_generic_realization(self):
        # Test outer realization
        outer_int = NestedOuter[int]
        self.assertEqual(outer_int.get_t(), int)
        
        inner_str = outer_int.NestedInner[str]
        
        self.assertEqual(inner_str.__name__, "NestedInner[str]")
        inst = inner_str()
        # This now passes because NestedInner is realized as a member of NestedOuter[int]
        self.assertEqual(inst.get_outer_t_name(), "int")
        self.assertEqual(inst.get_inner_u_name(), "str")

        outer_complex= NestedOuter[complex]
        inner_str = outer_complex.NestedInner[str]
        self.assertEqual(inner_str.__name__, "NestedInner[str]")
        inst = inner_str()
        self.assertEqual(inst.get_outer_t_name(), "complex")

        from cgfx.core.generics import _isUnrealizedGeneric as isUnrealizedGeneric
        self.assertTrue(all(isfunction(v) or not isUnrealizedGeneric(v) for k,v in generic_cache.items()), "All cached generic types should be realized")
        trace << format_as_table(generic_cache)

    def test_any_unsupported(self):
        @generic
        class Simple[T]: pass
        from typing import Any
        with self.assertRaisesRegex(TypeError, "should not have 'Any' type arguments"):
            Simple[Any] # type: ignore

    def test_wrong_arg_count(self):
        @generic
        class Simple[T]: pass
        with self.assertRaisesRegex(TypeError, "should have 1 type arguments"):
            Simple[int,str]

    def test_already_realized(self):
        @generic
        class Simple[T]: pass
        realized = Simple[int]
        with self.assertRaisesRegex(TypeError, "is already realized or not supported"):
            realized[int]

    def test_deeply_nested_realization(self):
        @generic
        class Outer[T]:
            @generic
            class Mid[U]:
                def get_types(self):
                    return T, U

        o_int = Outer[int]
        m_str = o_int.Mid[str]
        
        inst = m_str()
        self.assertEqual(inst.get_types(), (int, str))

    def test_class_and_static_methods_amendment(self):
        @generic
        class MemberTest[T]:
            @classmethod
            def create_t(cls):
                return T()
            
            @staticmethod
            def is_t(val):
                return isinstance(val, T) # type: ignore

        realized = MemberTest[list]
        self.assertEqual(realized.create_t(), [])
        self.assertTrue(realized.is_t([1, 2]))
        self.assertFalse(realized.is_t(1))

    def test_multi_level_inheritance_chains(self):
        @generic
        class Base[T]:
            def get_t(self): return T

        @generic
        class Mid[U](Base[U]):
            def get_u(self): return U

        @generic
        class Derived[V](Mid[V]):
            def get_v(self): return V

        realized = Derived[int]
        inst = realized()
        self.assertEqual(inst.get_t(), int)
        self.assertEqual(inst.get_u(), int)
        self.assertEqual(inst.get_v(), int)

    def test_realized_base_inheritance(self):
        @generic
        class Base[T]:
            def get_t(self): return T

        @generic
        class PartialMid[U](Base[int]):
            def get_u(self): return U

        from cgfx.core.generics import _isUnrealizedGeneric
        self.assertTrue(_isUnrealizedGeneric(PartialMid))
        
        # Now try to realize it fully
        realized = PartialMid[str]
        inst = realized()
        self.assertEqual(inst.get_t(), int)
        self.assertEqual(inst.get_u(), str)

    def test_project_as_pattern(self):
        # From main.py
        class projectAs[T]:
            def __class_getitem__(cls, item):
                _T= get_args(super().__class_getitem__(item))[0]
                return lambda x: x if isinstance(x, _T) else None
        
        projector = projectAs[int]
        self.assertEqual(projector(5), 5)
        self.assertIsNone(projector("5"))

    def test_concurrent_realization(self):
        import threading
        results = []
        def realize():
            # Realize the same type in multiple threads
            res = ConcurrentMap[int,str]
            map= res()
            map.GetOrAdd(5,"Sunil")
            results.append(res)

        threads = [threading.Thread(target=realize) for _ in range(20)]
        for t in threads: t.start()
        for t in threads: t.join()

        # Check if all results are the same instance
        first_res = results[0]
        for i, res in enumerate(results):
            self.assertIs(res, first_res, f"Thread {i} got a different type instance")

    def test_concurrent_realization_func(self):
        import threading
        @generic
        def concurrent_func[T](x: T) -> T: return x

        results = []
        def realize():
            # Realize the same function in multiple threads
            res = concurrent_func[float]
            results.append(res)

        threads = [threading.Thread(target=realize) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Check if all results are the same instance
        first_res = results[0]
        for i, res in enumerate(results):
            self.assertIs(res, first_res, f"Thread {i} got a different function instance")

@generic
class DerivedGenericDecorated[S](BaseGeneric[S]):
    def derived_method(self):
        return S

class TestGenericsInheritance(unittest.TestCase):
    def test_inheritance_closure_amendment(self):
        inst = DerivedGenericDecorated[complex]()
        self.assertEqual(inst.base_method(), complex)
        self.assertEqual(inst.derived_method(), complex)
        self.assertEqual(type(inst).__name__, "DerivedGenericDecorated[complex]")

    def test_expected_class_member_support(self):
        """
        Note that class members that are not function objects are not yet fully supported by closure amendment, 
        but are expected to be supported.
        """
        @generic
        class ClassMemberTest[T]:
            TYPE = T  # This is a class attribute
            
            @property
            def type_prop(self):
                return T

        realized = ClassMemberTest[int]

        # Property SHOULD work if it's a function (getter)
        inst = realized()
        self.assertEqual(inst.type_prop, int)
        
        # Class attribute check
        # self.assertEqual(realized.TYPE, int)
        pass

if __name__ == "__main__":
    unittest.main()
