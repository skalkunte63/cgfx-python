from cgfx.iterables import unique, NoMore, distinct

def test_unique_single_element():
    assert unique([1]) == 1
    assert unique(["test"]) == "test"

def test_unique_multiple_elements():
    assert unique([1, 2]) is None
    assert unique([1, 1]) is None # even if values are same, it's not a single element iterable
    assert unique([1, 2], -1) is -1

def test_unique_empty():
    assert unique([]) is None

def test_nomore_identity():
    assert NoMore is not None

def test_distinct():
    assert list(distinct([1, 2, 2, 3, 1, 4])) == [1, 2, 3, 4]
    assert list(distinct(["a", "b", "a"])) == ["a", "b"]
    assert list(distinct([])) == []
    assert list(distinct([1, 1, 1])) == [1]
