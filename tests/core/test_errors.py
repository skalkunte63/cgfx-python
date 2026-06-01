import pytest
import traceback
from cgfx.core import errors

def test_errors_format():
    try:
        def level2():
            raise ValueError("Inner error message")
        def level1():
            level2()
        level1()
    except Exception as e:
        formatted = errors.format(e)
        print(f"\nFormatted Exception:\n{formatted}")
        
        lines = formatted.splitlines()
        # Line 1: Exception type and message
        assert "ValueError: Inner error message" in lines[0]
        
        # Following lines: call stack
        # In Python traceback, it might include the call to level2, level1 and this test function.
        # The requirement says: "method, file and line number"
        
        # Check if we have stack frames
        assert len(lines) > 1
        
        # Verify innermost to outermost order
        # level2 (innermost) should be before level1, which should be before test_errors_format
        frame_names = [line.split()[1] for line in lines[1:]]
        assert "level2" in frame_names
        assert "level1" in frame_names
        assert "test_errors_format" in frame_names
        
        l2_idx = frame_names.index("level2")
        l1_idx = frame_names.index("level1")
        test_idx = frame_names.index("test_errors_format")
        
        assert l2_idx < l1_idx < test_idx, f"Order is wrong: {frame_names}"
        
        # Check format of a frame line (simple check for now)
        # Expected something like: "  at level2 in E:\git\cgpackage\tests\core\test_errors.py:line 7"
        # C# style is usually "   at Namespace.Class.Method(Args) in path\to\file.cs:line 123"
        found_level2 = False
        for line in lines[1:]:
            if "level2" in line and "test_errors.py" in line:
                found_level2 = True
                assert "at level2" in line
                assert "line" in line
        assert found_level2
