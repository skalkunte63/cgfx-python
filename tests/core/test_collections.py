import unittest
import threading
import time
from typing import TypeVar

from cgfx.core.collections import ConcurrentQue, ConcurrentMap, Map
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

class TestConcurrentMap(unittest.TestCase):
    def test_basic_ops(self):
        cd = ConcurrentMap[str, int]()
        cd["a"] = 1
        self.assertEqual(cd["a"], 1)
        self.assertEqual(len(cd), 1)
        self.assertTrue("a" in cd)
        self.assertFalse("b" in cd)
        del cd["a"]
        self.assertEqual(len(cd), 0)

    def test_get_or_add(self):
        cd = ConcurrentMap[str, int]()
        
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
        cd = ConcurrentMap[str, int]()
        
        # Test add
        val1 = cd.AddOrUpdate("a", 1, lambda k, old: old + 1)
        self.assertEqual(val1, 1)
        
        # Test update
        val2 = cd.AddOrUpdate("a", 1, lambda k, old: old + 5)
        self.assertEqual(val2, 6)
        self.assertEqual(cd["a"], 6)

    def test_try_add(self):
        cd = ConcurrentMap[str, int]()
        self.assertTrue(cd.TryAdd("a", 1))
        self.assertFalse(cd.TryAdd("a", 2))
        self.assertEqual(cd["a"], 1)

    def test_try_update(self):
        cd = ConcurrentMap[str, int]()
        cd["a"] = 1
        
        # Correct comparison value
        self.assertTrue(cd.TryUpdate("a", 2, 1))
        self.assertEqual(cd["a"], 2)
        
        # Incorrect comparison value
        self.assertFalse(cd.TryUpdate("a", 3, 1))
        self.assertEqual(cd["a"], 2)
        
        # Non-existent key
        self.assertFalse(cd.TryUpdate("b", 1, 0))

        # Direct update
        oldlen= len(cd)
        cd["a"] = 20
        self.assertEqual(cd["a"], 20)
        self.assertEqual(len(cd), oldlen)

    def test_try_remove(self):
        cd = ConcurrentMap[str, int]()
        cd["a"] = 1
        cd["b"] = None
        
        success, val = cd.TryRemove("a", 2)
        self.assertFalse(success)
        self.assertIsNone(val)
        self.assertTrue("a" in cd)
        self.assertEqual(cd["a"], 1)

        success, val = cd.TryRemove("a")
        self.assertTrue(success)
        self.assertEqual(val, 1)
        self.assertFalse("a" in cd)
        
        success, val = cd.TryRemove("a")
        self.assertFalse(success)
        self.assertIsNone(val)

        success, val = cd.TryRemove("b", 25)
        self.assertFalse(success)
        self.assertIsNone(val)
        self.assertTrue("b" in cd)

        success, val = cd.TryRemove("b", None)
        self.assertTrue(success)
        self.assertIsNone(val)
        self.assertFalse("b" in cd)

    def test_concurrency(self):
        cd = ConcurrentMap[int, int](None, 2000)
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

    def test_atomic_concurrency(self):
        from cgfx.core.atomics import Atomic
        cd = ConcurrentMap[int, Atomic[int]]()
        num_threads = 10
        ops_per_thread = 1000

        def worker():
            for i in range(ops_per_thread):
                res= cd.AddOrUpdate(i, Atomic(1), lambda k, old: (old, old.inc())[0])
                assert isinstance(res, Atomic)

        threads = [threading.Thread(target=worker) for _ in range(num_threads)]
        for t in threads: t.start()
        for t in threads: t.join()

        for i in range(ops_per_thread):
            self.assertEqual(cd[i].value, num_threads)

    def test_init_with_data(self):
        data = {"a": 1, "b": 2}
        cd = ConcurrentMap[str, int](data)
        self.assertEqual(len(cd), 2)
        self.assertEqual(cd["a"], 1)
        self.assertEqual(cd["b"], 2)

    def test_init_with_list(self):
        data = [("a", 1), ("b", 2)]
        cd = ConcurrentMap[str, int](data)
        self.assertEqual(len(cd), 2)
        self.assertEqual(cd["a"], 1)
        self.assertEqual(cd["b"], 2)

    def test_getitem_not_found(self):
        cd = ConcurrentMap[str, int]()
        with self.assertRaises(KeyError):
            _ = cd["missing"]

    def test_get_default(self):
        cd = ConcurrentMap[str, int]()
        # Test with specified default
        self.assertEqual(cd.get("missing", 42), 42)
        # Current implementation raises KeyError if no default is provided
        with self.assertRaises(KeyError):
            cd.get("missing")

    def test_factory(self):
        cd = ConcurrentMap[str, int](factory=lambda k: len(k))
        # get() should trigger factory
        self.assertEqual(cd.get("abc"), 3)
        self.assertEqual(cd["abcd"], 4)
        self.assertEqual(len(cd), 2)

    def test_factory_invalid(self):
        # Test that passing a value as factory raises TypeError
        with self.assertRaises(TypeError):
            ConcurrentMap[str, int](factory=0)

    def test_views(self):
        data = {"a": 1, "b": 2}
        cd = ConcurrentMap[str, int](data)
        self.assertEqual(set(cd.keys()), {"a", "b"})
        self.assertEqual(set(cd.values()), {1, 2})
        # Items are returned as tuples
        self.assertEqual(set(cd.items()), {("a", 1), ("b", 2)})

    def test_clear(self):
        cd = ConcurrentMap[str, int]({"a": 1, "b": 2})
        self.assertEqual(len(cd), 2)
        cd.clear()
        self.assertEqual(len(cd), 0)
        self.assertFalse("a" in cd)

    def test_iter(self):
        cd = ConcurrentMap[str, int]({"a": 1, "b": 2})
        keys = set()
        for k in cd:
            keys.add(k)
        self.assertEqual(keys, {"a", "b"})

    def test_repr(self):
        cd = ConcurrentMap[str, int]()
        r = repr(cd)
        self.assertTrue(r.startswith("ConcurrentMap"))
        self.assertTrue(r.endswith("()"))

    def test_delitem_not_found(self):
        cd = ConcurrentMap[str, int]()
        with self.assertRaises(KeyError):
            del cd["missing"]

    def test_large_resize(self):
        # minCapacity=16 to trigger resizes earlier
        cd = ConcurrentMap[int, int](minCapacity=16)
        n = 1000
        for i in range(n):
            cd[i] = i
        self.assertEqual(len(cd), n)
        for i in range(n):
            self.assertEqual(cd[i], i)

    def test_read_concurrency(self):
        """Verify that reads during heavy writes do not fail or return inconsistent data."""
        from cgfx.core.atomics import Atomic
        cd = ConcurrentMap[int, int]()
        num_writers = 5
        num_readers = 5
        ops_per_thread = 1000
        stop_event = threading.Event()
        errors = []

        def writer():
            try:
                for i in range(ops_per_thread):
                    cd.AddOrUpdate(i % 100, 1, lambda k, old: old+1)
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                while not stop_event.is_set():
                    # Perform various read operations
                    _ = cd.get(10,None)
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

class TestConcurrentQue(unittest.TestCase):
    def test_basic_ops(self):
        q = ConcurrentQue[int]()
        self.assertEqual(q.count, 0)

        q.enqueue(1)
        q.enqueue(2)
        self.assertEqual(q.count, 2)

        self.assertEqual(q.tryPeek(), 1)
        self.assertEqual(q.count, 2)

        self.assertEqual(q.dequeue(), 1)
        self.assertEqual(q.count, 1)

        self.assertEqual(q.dequeue(), 2)
        self.assertEqual(q.count, 0)

        self.assertIsNone(q.dequeue())
        self.assertIsNone(q.tryPeek())

    def test_init_with_data(self):
        q = ConcurrentQue[int]([1, 2, 3])
        self.assertEqual(q.count, 3)
        self.assertEqual(q.dequeue(), 1)
        self.assertEqual(q.dequeue(), 2)
        self.assertEqual(q.dequeue(), 3)
        self.assertIsNone(q.dequeue())

    def test_type_inference(self):
        # Infer from list
        q = ConcurrentQue([1, 2, 3])
        self.assertEqual(q.dequeue(), 1)
        self.assertIsInstance(q, ConcurrentQue[int])

        # Infer from sequence
        q2 = ConcurrentQue(["a", "b"])
        self.assertEqual(q2.dequeue(), "a")
        self.assertIsInstance(q2, ConcurrentQue[str])

        # Infer from iterator
        q2 = ConcurrentQue(iter([1j, 2j]))
        self.assertEqual(q2.dequeue(), 1j)
        self.assertIsInstance(q2, ConcurrentQue[complex])

        # Default to object if empty
        q3 = ConcurrentQue([])
        q3.enqueue(1.5)
        self.assertIsInstance(q3, ConcurrentQue[object], f"type is: {type(q3)}")
        self.assertEqual(q3.dequeue(), 1.5)
        self.assertIsInstance(ConcurrentQue(), ConcurrentQue[object])

    def test_none_enqueue(self):
        q = ConcurrentQue[int]()
        with self.assertRaises(ValueError):
            q.enqueue(None)

    def test_clear(self):
        q = ConcurrentQue[int]([1, 2, 3])
        q.clear()
        self.assertEqual(q.count, 0)
        self.assertIsNone(q.dequeue())

    def test_iter(self):
        q = ConcurrentQue[int]([1, 2, 3])
        items = [*q]
        self.assertEqual(items, [1, 2, 3])

    def test_concurrency_producers(self):
        q = ConcurrentQue[int](None, 2000)
        num_threads = 5
        items_per_thread = 1000

        def producer(start_val):
            for i in range(items_per_thread):
                q.enqueue(start_val + i)

        threads = [threading.Thread(target=producer, args=(i * items_per_thread,)) for i in range(num_threads)]
        for t in threads: t.start()

        deadline = time.time() + 15
        for t in threads:
            t.join(timeout=max(0, deadline - time.time()))
            if t.is_alive(): self.fail("Producer thread hung")

        q.tryPeek()
        self.assertEqual(q.count, num_threads * items_per_thread)

        results = set()
        while (item := q.dequeue()) is not None:
            results.add(item)
            if time.time() > deadline + 5: self.fail("Dequeue loop hung")

        self.assertEqual(len(results), num_threads * items_per_thread)

    def test_concurrency_consumers(self):
        num_items = 5000
        q = ConcurrentQue[int](range(num_items))

        consumed = []
        lock = threading.Lock()

        def consumer():
            start = time.time()
            while time.time() - start < 10:
                item = q.dequeue()
                if item is None: break
                with lock:
                    consumed.append(item)

        num_threads = 2
        threads = [threading.Thread(target=consumer) for _ in range(num_threads)]
        for t in threads: t.start()

        deadline = time.time() + 15
        for t in threads:
            t.join(timeout=max(0, deadline - time.time()))
            if t.is_alive(): self.fail("Consumer thread hung")

        self.assertEqual(len(consumed), num_items)
        self.assertEqual(len(set(consumed)), num_items)
        self.assertEqual(q.count, 0)

    def test_concurrent_producer_consumer(self):
        q = ConcurrentQue[int](minCapacity=32)
        num_items = 5000

        def producer():
            for i in range(num_items):
                q.enqueue(i)

        consumed = []

        def consumer():
            start = time.time()
            while len(consumed) < num_items and time.time() - start < 15:
                item = q.dequeue()
                if item is not None:
                    consumed.append(item)

        tp = threading.Thread(target=producer)
        tc = threading.Thread(target=consumer)

        tp.start()
        tc.start()

        tp.join(timeout=20)
        tc.join(timeout=20)

        if tp.is_alive() or tc.is_alive(): self.fail("Producer or Consumer thread hung")

        self.assertEqual(len(consumed), num_items)
        for i in range(num_items):
            self.assertEqual(consumed[i], i)

    def test_resizing_under_load(self):
        num_producers = 5
        items_per_producer = 500

        q = ConcurrentQue[int](minCapacity=num_producers * 64)

        def producer():
            for i in range(items_per_producer):
                q.enqueue(i)

        threads = [threading.Thread(target=producer) for _ in range(num_producers)]
        for t in threads: t.start()

        deadline = time.time() + 20
        for t in threads:
            t.join(timeout=max(0, deadline - time.time()))
            if t.is_alive(): self.fail("Resizing producer thread hung")

        self.assertEqual(q.count, num_producers * items_per_producer)

        count = 0
        while q.dequeue() is not None:
            count += 1
            if time.time() > deadline + 5: self.fail("Dequeue after resize hung")
        self.assertEqual(count, num_producers * items_per_producer)

if __name__ == '__main__':
    unittest.main()
