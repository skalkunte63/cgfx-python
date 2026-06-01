from cgfx.shell import CmdArgs

def test_cmd_args_parse_simple():
    ca = CmdArgs.Parse("test arg1 /opt:val")
    assert ca.Name == "test"
    assert "arg1" in ca.Positional
    assert ca.Options["opt"] == "val"

def test_cmd_args_iterable():
    ca = CmdArgs.Parse("test a b")
    assert [*ca] == ["a", "b"]
    assert len(ca) == 2

def test_cmd_args_indexing():
    ca = CmdArgs.Parse("test a 123")
    assert ca[0] == "a"
    assert ca[1] == "123"
    # Testing with default and type conversion
    assert ca[1, 0] == 123
    assert ca[2, "default"] == "default"

def test_cmd_args_negative_indexing():
    ca = CmdArgs.Parse("test arg0 arg1 123")
    assert ca[-1] == "123"
    assert ca[-1, 0] == 123
    assert ca[-2] == "arg1"
    assert ca[-3] == "arg0"
    assert ca[-4, "miss"] == "miss"

def test_cmd_args_indexing_exceptions():
    import pytest
    ca = CmdArgs.Parse("test a")
    with pytest.raises(IndexError):
        _ = ca[1]
    with pytest.raises(TypeError):
        _ = ca["invalid"]

def test_cmd_args_has_option():
    ca = CmdArgs.Parse("test /v /opt:val")
    assert "v" in ca.Options
    assert "opt" in ca.Options
    assert "missing" not in ca.Options

def test_cmd_args_get_option():
    ca = CmdArgs.Parse("test /n:10 /s:hello /flag:True")
    assert ca.Options["n", 0] == 10
    assert ca.Options["s"] == "hello"
    assert ca.Options.get("missing", "default") == "default"
    assert ca.Options["missing", "default"] == "default"
    assert ca.Options["flag", False] == True
    assert isinstance(ca.Options["flag", False], bool)

def test_cmd_args_quoted():
    ca = CmdArgs.Parse('test "quoted arg" /opt:"quoted val"')
    assert "quoted arg" in ca.Positional
    assert ca.Options["opt"] == "quoted val"

def test_cmd_args_slicing():
    ca = CmdArgs.Parse("test a b c d")
    assert ca[0:2] == ("a", "b")
    assert ca[1:] == ("b", "c", "d")
    assert ca[:-1] == ("a", "b", "c")
    assert ca[::2] == ("a", "c")

def test_cmd_args_float_defaults():
    ca = CmdArgs.Parse("test 1.5 /f:2.5")
    assert ca[0, 0.0] == 1.5
    assert isinstance(ca[0, 0.0], float)
    assert ca.Options["f", 0.0] == 2.5
    assert isinstance(ca.Options["f", 0.0], float)
    assert ca.Options.get("missing", "default") == "default"

def test_cmd_args_bool_defaults():
    # Note: bool("any non-empty string") is True in Python
    ca = CmdArgs.Parse("test True /b:True /f:False")
    assert ca[0, False] is True
    assert ca.Options["b", False] is True
    # bool("False") is True!
    assert ca.Options["f", False] is True
    assert ca[1, False] is False
