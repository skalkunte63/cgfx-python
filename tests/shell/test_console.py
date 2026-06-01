from cgfx.shell import cout, chout

def test_console_out_existence():
    assert cout is not None
    assert chout is not None

def test_console_out_chaining(capsys):
    # cout uses print, so we can capture stdout
    cout << "test" << "chain"
    captured = capsys.readouterr()
    assert "test\n" in captured.out
    assert "chain\n" in captured.out

def test_console_out_no_newline(capsys):
    chout << "test" << "no"
    captured = capsys.readouterr()
    assert "testno" in captured.out
