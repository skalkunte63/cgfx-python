from cgfx.shell import CommandShell, CmdArgs
import pytest

class MockShell(CommandShell):
    def testCmd(m, args: CmdArgs):
        m.called = True
        m.lastArgs = args

def test_command_discovery():
    shell = MockShell()
    assert "test" in shell.Commands
    assert shell.Name == "Mock"

def test_get_commands_non_interactive():
    shell = MockShell()
    args = CmdArgs.Parse("test arg1")
    cmds = list(shell.GetCommands("main", args))
    assert len(cmds) == 1
    assert cmds[0].Name == "test"

def test_get_commands_recursive():
    shell = MockShell()
    # Shell name is "Mock"
    args = CmdArgs.Parse("Mock test arg1")
    cmds = list(shell.GetCommands("Mock", args))
    assert len(cmds) == 1
    assert cmds[0].Name == "test"
    assert "arg1" in cmds[0].Positional

