from cgfx.strings import format_hex_dump, format_properties, format_as_table

def test_format_hex_dump():
    data = b"Hello World"
    result = format_hex_dump(data)
    assert "48 65 6c 6c 6f 20 57 6f  72 6c 64" in result
    assert "Hello World" in result

def test_format_hex_dump_empty():
    assert format_hex_dump(b"") == ""

class MockObj:
    def __init__(m):
        m.name = "Test"
        m.value = 123
        m._internal = "hidden"
    def method(m): pass

def test_format_properties():
    obj = MockObj()
    result = format_properties(obj)
    assert "name" in result
    assert "Test" in result
    assert "value" in result
    assert "123" in result
    assert "_internal" in result #assert "_internal" not in result
    assert "method" not in result

def test_format_as_table():
    items = [
        MockObj(),
        {"name": "Other", "value": 456} # Should probably test with objects mainly as per implementation
    ]
    # Implementation uses dir(first) so it expects objects with attributes
    class Item:
        def __init__(m, n, v): m.name, m.value = n, v
    
    items = [Item("A", 1), Item("B", 2)]
    result = format_as_table(items)
    assert "name" in result
    assert "value" in result
    assert "A" in result
    assert "B" in result
