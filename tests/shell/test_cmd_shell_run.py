import pytest
from cgfx.shell import CommandShell, CmdArgs

class MockShell(CommandShell):
    def __init__(m):
        super().__init__()
        m.ran_cmd = None
        m.ran_count = 0

    def testCmd(m, args: CmdArgs):
        m.ran_cmd = args
        m.ran_count += 1
        if "fail" in args.Options:
            raise ValueError("Intentional Failure")

def test_run_with_cmd_args():
    m = MockShell()
    ca = CmdArgs("test", ["pos1"])
    err = m.Run(ca)
    assert err is None
    assert m.ran_cmd.Name == "test"
    assert m.ran_cmd.Positional == ("pos1",)
    assert m.ran_count == 1

def test_run_with_string_and_args():
    m = MockShell()
    err = m.Run("test", "pos1", "/opt:val")
    assert err is None
    assert m.ran_cmd.Name == "test"
    assert m.ran_cmd.Positional == ("pos1",)
    assert m.ran_cmd.Options["opt"] == "val"
    assert m.ran_count == 1

def test_run_with_exception():
    m = MockShell()
    err = m.Run("test", "/fail")
    assert isinstance(err, ValueError)
    assert str(err) == "Intentional Failure"
    assert m.ran_count == 1

def test_run_interactive_exit(monkeypatch):
    # Mocking readline to return 'q' immediately
    m = MockShell()
    monkeypatch.setattr(m._consoleIn, "readline", lambda: "q")
    
    # Passing empty string to trigger prompting
    err = m.Run("")
    assert err is None
    # Initial empty command is yielded and tried (but likely doesn't match anything)
    # Then 'q' is read and loop terminates.
    assert m.ran_count == 0 

if __name__ == "__main__":
    pytest.main([__file__])
