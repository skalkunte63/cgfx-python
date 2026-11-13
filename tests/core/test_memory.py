import unittest
import ctypes
import sys
from cgfx.core.memory import AlignedArray

class TestMemory(unittest.TestCase):
    def test_aligned_array_alignment(self):
        size = 10
        word_size = ctypes.sizeof(ctypes.c_void_p)
        
        # Test default alignment (machine word)
        arr = AlignedArray[object](size)
        self.assertEqual(arr.address % word_size, 0)
        self.assertEqual(len(arr), size)
        
        # Test custom alignment (e.g., 64 bytes for cache line)
        alignment = 64
        arr2 = AlignedArray[object](size, alignment=alignment)
        self.assertEqual(arr2.address % alignment, 0)
        
    def test_aligned_array_lifecycle(self):
        class Trace:
            deleted = False
            def __del__(self):
                Trace.deleted = True

        obj = Trace()
        arr = AlignedArray[Trace](1)
        arr[0] = obj

        self.assertIs(arr[0], obj)

        # Remove reference to obj and arr
        obj= None
        del obj
        self.assertFalse(Trace.deleted)

        del arr
        # At this point, the object should be eligible for deletion
        import gc
        gc.collect()
        self.assertTrue(Trace.deleted)

    def test_aligned_array_iteration(self):
        arr = AlignedArray[int](3)
        arr[0] = 1
        arr[1] = 2
        arr[2] = 3
        
        self.assertEqual(list(arr), [1, 2, 3])

if __name__ == "__main__":
    unittest.main()
