from cgfx.core.ustr import ustr

def test_ustr_initialization():
    s = ustr("Hello")
    assert str(s) == "Hello"
    assert s == "hello"
    assert s == "HELLO"

def test_ustr_empty():
    s = ustr.Empty
    assert s == ""
    assert s is ustr.Empty
    assert s is not ""
    assert not s

def test_ustr_equality():
    s1 = ustr("Test")
    s2 = "tEsT"
    assert s1 == s2
    assert s2 == s1
    assert s1 == ustr(s2)

def test_ustr_hashing():
    d = {ustr("Key"): "value"}
    assert d["key"] == "value"
    assert d[ustr("KEY")] == "value"

def test_ustr_in_list():
    l = [ustr("A"), ustr("B")]
    assert "a" in l
    assert "B" in l
    assert "c" not in l

def test_ustr_casefold():
    s = ustr("Hello")
    assert s.casefold() == "hello"
    assert isinstance(s.casefold(), str)
    assert not isinstance(s.casefold(), ustr)

def test_ustr_startswith():
    s = ustr("HelloWorld")
    assert s.startswith("hello")
    assert s.startswith(ustr("HELLO"))
    assert s.startswith(("abc", "HELLO"))
    assert not s.startswith("world")
    assert s.startswith("world", 5)

def test_ustr_endswith():
    s = ustr("HelloWorld")
    assert s.endswith("world")
    assert s.endswith(ustr("WORLD"))
    assert s.endswith(("abc", "WORLD"))
    assert not s.endswith("hello")
    assert s.endswith("Hello", 0, 5)
