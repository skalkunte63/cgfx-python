from cgfx.shell import CmdArgs

def test_cmd_args_parse_simple():
    ca = CmdArgs.Parse("test arg1 /opt:val")
    assert ca.Name == "test"
    assert "arg1" in ca.Positional
    assert ca.GetOption("opt") == "val"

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

def test_cmd_args_has_option():
    ca = CmdArgs.Parse("test /v /opt:val")
    assert ca.HasOption("v") is True
    assert ca.HasOption("opt") is True
    assert ca.HasOption("missing") is False

def test_cmd_args_get_option():
    ca = CmdArgs.Parse("test /n:10 /s:hello")
    assert ca.GetOption("n", 0) == 10
    assert ca.GetOption("s") == "hello"
    assert ca.GetOption("missing", "default") == "default"

def test_cmd_args_quoted():
    ca = CmdArgs.Parse('test "quoted arg" /opt:"quoted val"')
    assert "quoted arg" in ca.Positional
    assert ca.GetOption("opt") == "quoted val"
