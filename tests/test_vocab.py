from app.vocab import parse_value, same_value

ENUM = {"type": "enum", "values": ["a", "b"]}
NUM = {"type": "number", "min": 10, "max": 20}
TEXT = {"type": "text"}
LIST = {"type": "list", "values": ["x", "y"]}


def test_text_strips_collapses_and_cuts():
    assert parse_value(TEXT, "  hello \n  world ", None) == (True, "hello world")
    ok, v = parse_value(TEXT, "a" * 500, None)
    assert ok and len(v) == 300


def test_text_rejects_empty_and_symbols_only():
    for bad in (None, "", "   ", "...", "-- !!"):
        assert parse_value(TEXT, bad, None) == (False, None)


def test_text_keeps_digits_only():
    assert parse_value(TEXT, "1234", None) == (True, "1234")


def test_enum_list_number():
    assert parse_value(ENUM, " A ", None) == (True, "a")
    assert parse_value(ENUM, "c", None) == (False, None)
    assert parse_value(LIST, "X, y, z", None) == (True, ["x", "y"])
    assert parse_value(NUM, None, 12.0) == (True, 12)
    assert parse_value(NUM, None, 12.5) == (True, 12.5)
    assert parse_value(NUM, None, 99) == (False, None)
    assert parse_value(NUM, None, float("nan")) == (False, None)


def test_same_value():
    assert same_value("A", "a") and same_value(1, 1.0000000001)
    assert same_value(["a", "b"], ["B", "a"])
    assert not same_value(True, 1) and not same_value("a", "b")
