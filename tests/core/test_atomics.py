import sys
import ctypes

import pytest
from cgfx.core.atomics import Atomic, AtomicArray
from cgfx.core.ustr import ustr
import threading

def test_atomic_obj_init():
    # Test with initial value
    a = Atomic("hello")
    assert a.value == "hello"
    
    # Test with None
    b = Atomic(None)
    assert b.value is None
    
    # Test default init
    c = Atomic()
    assert c.value is None

def test_atomic_obj_swap():
    a = Atomic[str]("initial")
    old = a.swap("new")
    assert old == "initial"
    assert a.value == "new"

def test_atomic_obj_change_success():
    a = Atomic(100)
    # change(fromVal, toVal) -> returns expected (fromVal)
    old = a.change(100, 200)
    assert old == 100
    assert a.value == 200

def test_atomic_obj_change_failure():
    a = Atomic(100)
    # Try to change from wrong value
    old = a.change(150, 200)
    assert old == 100 # returns the current value which was expected but not matched
    assert a.value == 100 # value remains unchanged

def test_atomic_obj_dunder_methods():
    a = Atomic("test")
    assert str(a) == str("test")
    assert repr(a) == repr("test")
    assert bool(a) is True
    
    b = Atomic("")
    assert bool(b) is False
    
    c = Atomic()
    assert str(c) == "None"
    assert bool(c) is False
    assert not c
    assert False if c else True
    if c : raise AssertionError("c should be False")

def test_atomic_obj_complex_objects():
    data = {"key": "value"}
    a = Atomic(data)
    assert a.value == data
    assert a.value is data # Should be the same object
    
    new_data = [1, 2, 3]
    a.swap(new_data)
    assert a.value == new_data
    assert a.value is new_data

def test_atomic_obj_none_safety():
    a = Atomic(None)
    assert a.value is None
    
    # swap None for something
    old = a.swap("something")
    assert old is None
    assert a.value == "something"
    
    # swap something for None
    old = a.swap(None)
    assert old == "something"
    assert a.value is None
    
    # change None to something
    a.change(None, "new")
    assert a.value == "new"
    
    # change something to None
    a.change("new", None)
    assert a.value is None

    # change None to None (success)
    old = a.change(None, None)
    assert old is None
    assert a.value is None

    # change None to something else when it is already something else (failure)
    a.swap("A")
    old = a.change(None, "B")
    assert old == "A"
    assert a.value == "A"

def test_atomic_obj_call():
    a = Atomic("callable")
    assert a() == "callable"
    a.swap("updated")
    assert a() == "updated"

def test_atomic_obj_type_hinting():
    # Verify that Atomic[T] works and doesn't crash
    a = Atomic[int](10)
    assert isinstance(a, Atomic)
    assert a.value == 10
    assert type(a).__name__ == "Atomic[int]"
    assert type(a).__origin__ == Atomic
    
    b = Atomic[list](["a", "b"])
    assert b.value == ["a", "b"]
    assert type(b).__name__ == "Atomic[list]"

def test_atomic_obj_sequential_updates():
    a = Atomic(1)
    for i in range(2, 11):
        old = a.swap(i)
        assert old == i - 1
        assert a.value == i
    
    for i in range(10, 20):
        old = a.change(i, i + 1)
        assert old == i
        assert a.value == i + 1

def test_atomic_ptr_resolves_target_type():
    x = ctypes.c_int(5)
    a = Atomic(ctypes.pointer(x))
    assert type(a) is Atomic[ctypes.c_int]
    assert isinstance(a, Atomic)

    # py_object targets resolve to the referenced object's type, or 'object' by default
    assert type(Atomic(ctypes.pointer(ctypes.py_object("obj")))) is Atomic[str]
    assert type(Atomic(ctypes.pointer(ctypes.py_object([1])))) is Atomic[list]
    assert type(Atomic(ctypes.pointer(ctypes.py_object(None)))) is Atomic[object]
    empty = Atomic(ctypes.pointer(ctypes.py_object())) # slot holds no object (NULL)
    assert type(empty) is Atomic[object]
    assert empty.value is None and empty.change("y", "z") is None # a NULL slot reads as None
    assert empty.swap("x") is None and empty.value == "x"

    # An already realized Atomic is not re-resolved
    assert type(Atomic[int](ctypes.pointer(x))) is Atomic[int]

def test_atomic_ptr_integral_operates_in_place():
    x = ctypes.c_int(5)
    a = Atomic(ctypes.pointer(x))
    assert a.value == 5

    x.value = 7 # changes through the original location are visible
    assert a() == 7

    assert a.swap(-3) == 7
    assert x.value == -3

    assert a.change(-3, 10) == -3
    assert x.value == 10

    assert a.change(99, 11) == 10 # failure returns the current value
    assert x.value == 10

def test_atomic_ptr_integral_kinds():
    u = ctypes.c_uint8(255)
    a = Atomic(ctypes.pointer(u))
    assert a.value == 255
    assert a.swap(1) == 255 and u.value == 1

    b = ctypes.c_bool(False)
    f = Atomic(ctypes.pointer(b))
    assert f.value is False and not f
    assert f.change(False, True) is False
    assert b.value is True and f.value is True

    q = ctypes.c_int64(-(2**62))
    g = Atomic(ctypes.pointer(q))
    assert g.swap(2**62) == -(2**62) and q.value == 2**62

def test_atomic_ptr_struct_field():
    class Pt(ctypes.Structure): _fields_ = [("x", ctypes.c_int32), ("y", ctypes.c_int32)]
    pt = Pt(1, 2)
    y = Atomic(ctypes.pointer(ctypes.c_int32.from_buffer(pt, Pt.y.offset)))
    y.swap(42)
    assert (pt.x, pt.y) == (1, 42)

def test_atomic_ptr_py_object_operates_in_place():
    data, other = ["data"], ["other"]
    o = ctypes.py_object(data)
    a = Atomic(ctypes.pointer(o))
    assert a.value is data

    rc_data, rc_other = sys.getrefcount(data), sys.getrefcount(other)
    assert a.swap(other) is data
    assert o.value is other
    assert sys.getrefcount(other) == rc_other + 1 # now referenced by the slot
    assert sys.getrefcount(data) == rc_data - 1   # released by the slot

    assert a.change(other, data) is other
    assert o.value is data
    assert a.change(other, None) is data # failure
    assert o.value is data

def test_atomic_owned_refcounts_balance():
    first, second, third = ["first"], ["second"], ["third"]
    counts = lambda: [sys.getrefcount(first), sys.getrefcount(second), sys.getrefcount(third)]
    rc = counts()

    a = Atomic(first)
    assert counts() == [rc[0] + 1, rc[1], rc[2]] # held by the slot

    assert a.swap(second) is first
    assert counts() == [rc[0], rc[1] + 1, rc[2]]

    assert a.change(second, third) is second
    assert a.change(second, first) is third # failure leaves counts untouched
    assert a.value is third and a() is third
    assert counts() == [rc[0], rc[1], rc[2] + 1]

    del a # the owned slot releases its last value
    assert counts() == rc

def test_atomic_ptr_keeps_target_alive():
    import gc
    a = Atomic(ctypes.pointer(ctypes.c_int(123)))
    gc.collect()
    assert a.value == 123

def test_atomic_ptr_invalid():
    with pytest.raises(ValueError): Atomic(ctypes.POINTER(ctypes.c_int)())
    with pytest.raises(TypeError): Atomic(ctypes.pointer(ctypes.c_double(1.0)))

def test_atomic_obj_thread_safety():
    import gc

    # We must ensure all objects used are kept alive
    # and we use change() for atomic updates.
    iterations = 100
    num_threads = 4
    vals = [complex(i) for i in range(num_threads * iterations + 1)]
    before= [*map(sys.getrefcount, vals)]

    print(f"\nBefore: {before}")

    a = Atomic(vals[0])
    attempts = Atomic(0) # Track total attempts

    def worker():
        for _ in range(iterations):
            while True:
                # Increment attempts atomically
                attempts.inc()

                current_val = a.value
                current_idx = vals.index(current_val)
                next_val = vals[current_idx + 1]
                if a.change(current_val, next_val) == current_val:
                    break
                    
    threads = [threading.Thread(target=worker) for _ in range(num_threads)]
    for t in threads: t.start()
    for t in threads: t.join()

    # The proof of concurrency:
    # Total successful increments = num_threads * iterations (400)
    # If attempts > 400, then at least one thread had to retry due to a collision.
    assert attempts.value > num_threads * iterations, "No contention detected; threads might have run sequentially."

    assert a() == num_threads * iterations

    a.swap(None)
    after= [*map(sys.getrefcount, vals)]
    assert all(b == a for b, a in zip(before, after))

def test_atomic_inc_dec():
    # Test with c_int
    x = ctypes.c_int(10)
    a = Atomic(ctypes.pointer(x))
    
    # inc returns the new value
    assert a.inc() == 11
    assert a.value == 11
    assert x.value == 11
    
    assert a.inc() == 12
    assert a.value == 12
    
    # dec returns the new value
    assert a.dec() == 11
    assert a.value == 11
    assert x.value == 11
    
    assert a.dec() == 10
    assert a.value == 10

def test_atomic_inc_dec_unsigned():
    # Test with c_uint8
    u = ctypes.c_uint8(255)
    a = Atomic(ctypes.pointer(u))
    
    # Overflow behavior depends on atomics/ctypes
    assert a.dec() == 254
    assert a.inc() == 255
    # The return value from Atomic.inc() is the result of Python addition: view.fetch_inc()+1
    # fetch_inc() returns the value before increment.
    # For a uint8, fetch_inc() returns 255. 255 + 1 = 256 in Python.
    # However, the underlying memory is updated to 0.
    res = a.inc()
    assert res == 256
    assert a.value == 0
    assert u.value == 0
    
def test_atomic_inc_dec_errors():
    # inc/dec not supported for py_object (holdsRef)
    a = Atomic("string")
    with pytest.raises(NotImplementedError):
        a.inc()
    with pytest.raises(NotImplementedError):
        a.dec()
        
    b = Atomic(10)
    assert b.inc() == 11
    assert b.value == 11

def test_atomic_lshift_operator():
    a = Atomic("initial")
    # atomic << "new" should call swap and return "initial"
    
    old = a << "new"
    assert old == "initial"
    assert a.value == "new"
    
    # Testing the actual operator usage
    b = Atomic(10)
    
    prev = (b << 20)
    assert prev == 10
    assert b.value == 20

    # If the user uses it as an operator:
    c = Atomic(30)
    d = c << 40
    assert d == 30
    assert c.value == 40

def test_atomic_array_alignment():
    size = 10
    word_size = ctypes.sizeof(ctypes.c_void_p)
    
    # Test alignment (machine word)
    arr = AtomicArray[object](size)
    assert arr.address % word_size == 0
    assert len(arr) == size

def test_atomic_array_lifecycle():
    class Trace:
        deleted = False
        def __del__(self):
            Trace.deleted = True

    obj = Trace()
    arr = AtomicArray[Trace](1)
    arr[0] = obj

    assert arr[0] is obj

    # Remove reference to obj and arr
    obj = None
    assert not Trace.deleted

    del arr
    # At this point, the object should be eligible for deletion
    import gc
    gc.collect()
    assert Trace.deleted

def test_atomic_array_iteration():
    arr = AtomicArray[int](3)
    arr[0] = 1
    arr[1] = 2
    arr[2] = 3
    
    assert list(arr) == [1, 2, 3]

def test_atomic_array_changeitem():
    arr = AtomicArray[int](3)
    # default value for int is 0
    assert arr[0] == 0
    
    # Successful change from default
    old = arr.changeitem(0, 0, 100)
    assert old == 0
    assert arr[0] == 100
    
    # Successful change from 100 to 200
    old = arr.changeitem(0, 100, 200)
    assert old == 100
    assert arr[0] == 200
    
    # Failed change (wrong fromVal)
    old = arr.changeitem(0, 100, 300)
    assert old == 200 # returns actual current value
    assert arr[0] == 200 # stays at 200

def test_atomic_array_concurrency():
    import threading
    import random
    
    size = 10
    iterations = 500
    num_threads = 4
    arr = AtomicArray[int](size)
    attempts = Atomic[int](0)
    
    # We want to verify that multiple threads can safely increment values in the array
    # using changeitem (Compare-and-Swap).
    
    def worker():
        for _ in range(iterations):
            # Pick a random index to increment
            idx = random.randint(0, size - 1)
            while True:
                # Track total attempts to prove contention
                attempts.inc()
                current = arr[idx]
                # Try to increment atomically
                if arr.changeitem(idx, current, current + 1) == current:
                    break
                # If changeitem returns something else, another thread beat us to it,
                # so we retry with the new current value.

    threads = [threading.Thread(target=worker) for _ in range(num_threads)]
    for t in threads: t.start()
    for t in threads: t.join()
    
    # The total sum should be exactly num_threads * iterations
    assert sum(arr) == num_threads * iterations
    
    # If there was any contention, attempts should be > total successful increments
    # Note: On some systems/runs it might be equal if no contention occurred by chance,
    # but with 4 threads and 10 slots it's highly likely.
    # In test_atomic_obj_thread_safety it is also asserted.
    assert attempts.value > num_threads * iterations

def test_atomic_array_concurrency_different_indices():
    import threading
    
    size = 100
    arr = AtomicArray[int](size)
    
    def worker(start_idx, count):
        for i in range(start_idx, start_idx + count):
            arr[i] = i
            
    num_threads = 4
    chunk_size = size // num_threads
    threads = []
    for i in range(num_threads):
        t = threading.Thread(target=worker, args=(i * chunk_size, chunk_size))
        threads.append(t)
        t.start()
        
    for t in threads: t.join()
    
    for i in range(size):
        assert arr[i] == i

def test_atomic_array_ustr_iteration():
    arr = AtomicArray[ustr](3)
    arr[0] = ustr("A")
    arr[1] = ustr("B")
    arr[2] = ustr("C")
    
    assert list(arr) == ["a", "b", "c"]
    assert all(isinstance(x, ustr) for x in arr)
    assert arr[0] == "A"
    assert arr[0] is not "A" # Should be ustr object

def test_atomic_array_ustr_changeitem():
    arr = AtomicArray[ustr](3)
    # default value for ustr is ustr.Empty
    assert arr[0] == ""
    assert arr[0] is ustr.Empty
    
    # Successful change from default
    val1 = ustr("Value1")
    old = arr.changeitem(0, ustr.Empty, val1)
    assert old is ustr.Empty
    assert arr[0] is val1
    
    # Successful change from val1 to val2
    val2 = ustr("Value2")
    old = arr.changeitem(0, val1, val2)
    assert old is val1
    assert arr[0] is val2
    
    # Failed change (wrong fromVal)
    val3 = ustr("Value3")
    old = arr.changeitem(0, val1, val3)
    assert old is val2 # returns actual current value
    assert arr[0] is val2 # stays at val2

def test_atomic_array_ustr_concurrency():
    import threading
    import random
    
    size = 10
    iterations = 500
    num_threads = 4
    arr = AtomicArray[ustr](size)
    attempts = Atomic[int](0)
    
    # Verify that multiple threads can safely update ustr objects in the array
    def worker():
        for _ in range(iterations):
            idx = random.randint(0, size - 1)
            while True:
                attempts.inc()
                current = arr[idx]
                
                # Simulate a shared counter represented as ustr
                try:
                    next_val = ustr(str(int(current) + 1)) if current != "" else ustr("1")
                except ValueError:
                    next_val = ustr("1")

                if arr.changeitem(idx, current, next_val) is current:
                    break

    threads = [threading.Thread(target=worker) for _ in range(num_threads)]
    for t in threads: t.start()
    for t in threads: t.join()
    
    # The total sum of integers in the array should be num_threads * iterations
    total = sum(int(x) if x != "" else 0 for x in arr)
    assert total == num_threads * iterations
    assert attempts.value > num_threads * iterations

def test_atomic_array_repr():
    from cgfx.core.types import nameOf
    a = AtomicArray[int](10)
    expected_name = nameOf(type(a))
    assert repr(a) == f"{expected_name}(10)"
    
    b = AtomicArray[str](5)
    expected_name_b = nameOf(type(b))
    assert repr(b) == f"{expected_name_b}(5)"