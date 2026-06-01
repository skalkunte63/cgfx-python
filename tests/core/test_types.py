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
