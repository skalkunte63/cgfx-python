from cgfx.shell import CmdEditor
import pytest

def test_cmd_editor_initialization():
    editor = CmdEditor()
    assert editor.buffer == ""
    assert editor.Pos == 0

def test_cmd_editor_pos_setter():
    editor = CmdEditor()
    # We can't easily test redraw because it calls print()
    # But we can test if it updates _pos
    editor.Pos = 5
    # The setter clamps it to len(_buffer), which is 0
    assert editor.Pos == 0
