import unittest
import threading
from typing import TypeVar

from cgfx.core.collections import ConcurrentDict, Map
from cgfx.core.ustr import ustr
from cgfx.core.types import asType


class TestMap(unittest.TestCase):
    def test_map_basic(self):
        m = Map[str, int]()
        m["a"] = 1
        self.assertEqual(m["a"], 1)
        self.assertEqual(m.get("a"), 1)
        self.assertEqual(m.get("b", 2), 2)
        self.assertTrue("a" in m)

    def test_map_pop(self):
        m = Map[str, int](a=1, b=2)
        self.assertEqual(m.pop("a"), 1)
        self.assertNotIn("a", m)
        self.assertEqual(m.pop("c", 3), 3)
        self.assertEqual(m.popitem(), ('b',2))

        m = Map({'a': 1, 'b': 2})
        self.assertEqual(type(m), Map[str,int])
        self.assertEqual(m.pop("a"), 1)
        self.assertNotIn("a", m)
        self.assertEqual(m.pop("c", 3), 3)
        self.assertEqual(m.popitem(), ('b',2))

    def test_map_setdefault(self):
        m = Map[str, int]()
        self.assertEqual(m.setdefault("a", 1), 1)
        self.assertEqual(m["a"], 1)
        self.assertEqual(m.setdefault("a", 2), 1)
        
    def test_map_update(self):
        m = Map[str, int](a=1)
        m.update({"b": 2}, c=3)
        self.assertEqual(m["b"], 2)
        self.assertEqual(m["c"], 3)
        
    def test_map_keys_items(self):
        m = Map[str, int](a=1, b=2)
        self.assertEqual(set(m.keys()), {"a", "b"})
        self.assertEqual(set(m.items()), {("a", 1), ("b", 2)})

    def test_map_fromkeys(self):
        m = Map.fromkeys(["a", "b"], 0)
        self.assertIsInstance(m, Map)
        self.assertIsInstance(m, Map[str,int])
        self.assertEqual(m["a"], 0)
        self.assertEqual(m["b"], 0)

    def test_map_reversed(self):
        m = Map[str, int](a=1, b=2)
        self.assertEqual(list(reversed(m)), ["b", "a"])

    def test_map_with_keyid(self):
        m = Map[str, int](keyid=lambda k: k.casefold())
        m["A"] = 1
        self.assertEqual(m["a"], 1)

        mmm= Map[TypeVar, type](Q=ustr, TResult=int, keyid=lambda tvar: tvar.__name__)
        mmm.update(Z=complex, TExtra=str)

        Q=TypeVar('Q'); TResult=TypeVar('TResult')

        assert mmm[Q] is ustr
        assert mmm[TResult] is int
        assert TypeVar('TExtra') in mmm
        assert all(asType[TypeVar](k) for k in mmm.keys())
        assert all(asType[type](v) for v in mmm.values())
        assert all(asType[TypeVar](k) and asType[type](v) for k, v in mmm.items())

        # Should fail to set custom keyid if passed positionally
        m2 = Map[str, int](lambda k: k.lower())
        # The lambda is now in *args, so it's passed to _xform.
        # _xform ignores anything that isn't a tuple or dict.
        # So keyid defaults to identity.
        self.assertEqual(m2._id("A"), "A")
        m2["A"] = 1
        with self.assertRaises(KeyError):
            _ = m2["a"]

class TestConcurrentDict(unittest.TestCase):
    def test_basic_ops(self):
        cd = ConcurrentDict[str, int]()
        cd["a"] = 1
        self.assertEqual(cd["a"], 1)
        self.assertEqual(len(cd), 1)
        self.assertTrue("a" in cd)
        self.assertFalse("b" in cd)
        del cd["a"]
        self.assertEqual(len(cd), 0)

    def test_get_or_add(self):
        cd = ConcurrentDict[str, int]()
        
        # Test add with value
        val1 = cd.GetOrAdd("a", 1)
        self.assertEqual(val1, 1)
        self.assertEqual(cd["a"], 1)
        
        # Test get existing
        val2 = cd.GetOrAdd("a", 2)
        self.assertEqual(val2, 1)
        
        # Test add with factory
        val3 = cd.GetOrAdd("b", lambda k: len(k) * 10)
        self.assertEqual(val3, 10)
        self.assertEqual(cd["b"], 10)

    def test_add_or_update(self):
        cd = ConcurrentDict[str, int]()
        
        # Test add
        val1 = cd.AddOrUpdate("a", 1, lambda k, old: old + 1)
        self.assertEqual(val1, 1)
        
        # Test update
        val2 = cd.AddOrUpdate("a", 1, lambda k, old: old + 5)
        self.assertEqual(val2, 6)
        self.assertEqual(cd["a"], 6)

    def test_try_add(self):
        cd = ConcurrentDict[str, int]()
        self.assertTrue(cd.TryAdd("a", 1))
        self.assertFalse(cd.TryAdd("a", 2))
        self.assertEqual(cd["a"], 1)

    def test_try_update(self):
        cd = ConcurrentDict[str, int]()
        cd["a"] = 1
        
        # Correct comparison value
        self.assertTrue(cd.TryUpdate("a", 2, 1))
        self.assertEqual(cd["a"], 2)
        
        # Incorrect comparison value
        self.assertFalse(cd.TryUpdate("a", 3, 1))
        self.assertEqual(cd["a"], 2)
        
        # Non-existent key
        self.assertFalse(cd.TryUpdate("b", 1, 0))

    def test_try_remove(self):
        cd = ConcurrentDict[str, int]()
        cd["a"] = 1
        
        success, val = cd.TryRemove("a")
        self.assertTrue(success)
        self.assertEqual(val, 1)
        self.assertFalse("a" in cd)
        
        success, val = cd.TryRemove("a")
        self.assertFalse(success)
        self.assertIsNone(val)

    def test_concurrency(self):
        cd = ConcurrentDict[int, int]()
        num_threads = 10
        ops_per_thread = 1000
        
        def worker():
            for i in range(ops_per_thread):
                cd.GetOrAdd(i, 0)
                cd.AddOrUpdate(i, 1, lambda k, old: old + 1)
        
        threads = [threading.Thread(target=worker) for _ in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join()
        
        for i in range(ops_per_thread):
            self.assertEqual(cd[i], num_threads)

    def test_read_concurrency(self):
        """Verify that reads during heavy writes do not fail or return inconsistent data."""
        cd = ConcurrentDict[int, int]()
        num_writers = 5
        num_readers = 5
        ops_per_thread = 1000
        stop_event = threading.Event()
        errors = []

        def writer():
            try:
                for i in range(ops_per_thread):
                    cd.AddOrUpdate(i % 100, 1, lambda k, old: old + 1)
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                while not stop_event.is_set():
                    # Perform various read operations
                    _ = cd.Get(10)
                    _ = 10 in cd
                    _ = len(cd)
                    _ = [*cd]
            except Exception as e:
                errors.append(e)

        writer_threads = [threading.Thread(target=writer) for _ in range(num_writers)]
        reader_threads = [threading.Thread(target=reader) for _ in range(num_readers)]

        for t in reader_threads: t.start()
        for t in writer_threads: t.start()
        
        for t in writer_threads: t.join()
        stop_event.set()
        for t in reader_threads: t.join()

        self.assertEqual(len(errors), 0, f"Encountered errors during read/write concurrency: {errors}")

    def test_sharding_distribution(self):
        """Verify that items are distributed across multiple segments."""
        concurrencyLevel = 4
        cd = ConcurrentDict[int, int](concurrencyLevel=concurrencyLevel)
        
        # Fill with some data
        for i in range(100):
            cd[i] = i
            
        # Check that segments are not all empty
        segments_with_data = sum(1 for s in cd._segments if len(s.data) > 0)
        self.assertGreater(segments_with_data, 1, "Data should be distributed across multiple segments")
        self.assertEqual(len(cd), 100)

if __name__ == '__main__':
    unittest.main()
