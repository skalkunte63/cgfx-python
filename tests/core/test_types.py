from typing import Annotated

from cgfx.core import asType, attribute, getAttributes
from cgfx.core.types import codeToFunction
from cgfx.shell import CommandShell
from cgfx.strings import ustr


def test_attributes():
    class MyAttr(attribute):
        def __init__(self, value):
            self.value = value

    @MyAttr("class")
    class TestClass:
        @MyAttr("method")
        def method(self):
            pass

    # Test class attributes
    attrs = getAttributes(TestClass, MyAttr)
    assert len(attrs) == 1
    assert attrs[0].value == "class"

    # Test method attributes
    attrs = getAttributes(TestClass.method, MyAttr)
    assert len(attrs) == 1
    assert attrs[0].value == "method"

    # Test Annotated attributes
    T = Annotated[ustr, MyAttr("annotated")]
    attrs = getAttributes(T, MyAttr)
    assert len(attrs) == 1
    assert attrs[0].value == "annotated"

    # Test non-existent attributes
    assert len(getAttributes(TestClass, int)) == 0

def test_as_type():
    class MockShell(CommandShell):
        pass

    assert asType(int, 10) == 10
    assert asType(str, "hello") == "hello"
    assert asType(int, "10") is None
    assert asType(float, 1) is None # int is not float in isinstance
    assert asType(CommandShell, MockShell()) is not None

def test_default_of():
    from cgfx.core.types import default_of
    from cgfx.strings.ustr import ustr
    assert default_of(int) == 0
    assert default_of(str) == ""
    assert default_of(ustr) is ustr.Empty
    assert default_of(bool) is False
    assert default_of(float) == 0.0
    assert default_of(list) == []
    assert default_of(dict) == {}
    assert default_of(set) == set()
    assert default_of(tuple) == ()
    assert default_of(object) is None
    class MyClass: pass
    assert default_of(MyClass) is None

    class CustomDefault:
        @classmethod
        def __default_of__(cls): return cls(42)
        def __init__(self, val): self.val = val
    
    default_instance = default_of(CustomDefault)
    assert isinstance(default_instance, CustomDefault)
    assert default_instance.val == 42

def test_code_to_function():
    def original_func(a, b):
        return a + b
    
    code = original_func.__code__
    new_func = codeToFunction(code)
    
    assert new_func(1, 2) == 3
    assert new_func.__name__ == "original_func"
    assert new_func is not original_func

    # Test with custom name
    new_func_named = codeToFunction(code, name="custom_name")
    assert new_func_named(5, 5) == 10
    assert new_func_named.__name__ == "custom_name"
