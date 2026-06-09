from cgfx.core import asType
from cgfx.shell import CommandShell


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
        def __default_of__(cls):
            return cls(42)
        def __init__(self, val):
            self.val = val
    
    default_instance = default_of(CustomDefault)
    assert isinstance(default_instance, CustomDefault)
    assert default_instance.val == 42
