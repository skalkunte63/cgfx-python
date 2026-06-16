import pytest
from cgfx.core.atomics import Atomic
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

def test_atomic_obj_value_property():
    a = Atomic(10)
    assert a.value == 10
    
    # Test changing value directly via addr (it's a ctypes.Structure now)
    new_val = 20
    a._addr = id(new_val)
    # We also need to update a._obj to keep strong reference
    a._obj = new_val
    assert a.value == 20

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

def test_atomic_obj_thread_safety():
    # We must ensure all objects used are kept alive
    # and we use change() for atomic updates.
    iterations = 100
    num_threads = 4
    vals = [i for i in range(num_threads * iterations + 1)]
    
    a = Atomic(vals[0])
    
    def worker():
        for _ in range(iterations):
            while True:
                current_val = a.value
                current_idx = vals.index(current_val)
                next_val = vals[current_idx + 1]
                if a.change(current_val, next_val) == current_val:
                    break
                    
    threads = [threading.Thread(target=worker) for _ in range(num_threads)]
    for t in threads: t.start()
    for t in threads: t.join()
    
    assert a.value == num_threads * iterations
