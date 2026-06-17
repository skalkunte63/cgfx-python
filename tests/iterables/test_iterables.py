from cgfx.iterables import unique, NoMore, distinct, flatmap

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

def test_flatmap_basic():
    # Mixed items and iterables
    assert list(flatmap(1, [2, 3], 4, (5, 6))) == [1, 2, 3, 4, 5, 6]

def test_flatmap_single_type():
    assert list(flatmap(1, 2, 3)) == [1, 2, 3]

def test_flatmap_iterables_only():
    assert list(flatmap([1, 2], [3, 4])) == [1, 2, 3, 4]

def test_flatmap_strings():
    # Strings and bytes are not flattened even though they are Iterable.
    assert list(flatmap("a", ["b", "c"])) == ["a", "b", "c"]
    assert list(flatmap("abc")) == ["abc"]
    assert list(flatmap(b"123", [b"4", b"5"])) == [b"123", b"4", b"5"]

def test_flatmap_empty():
    assert list(flatmap()) == []

def test_flatmap_nested_iterables():
    # Only one level of flattening is usually expected for "flatmap" style variadic args
    assert list(flatmap([1, [2, 3]], 4)) == [1, [2, 3], 4]
