"""Tests for format messages and their layouts."""

import pytest

from yuva.ulog import ULogError
from yuva.ulog.formats import (
    MAX_NESTING,
    Field,
    Format,
    build_layouts,
    check_circles,
    parse_format,
)


def formats(*texts: str) -> dict[str, Format]:
    parsed = [parse_format(text.encode()) for text in texts]
    return {fmt.name: fmt for fmt in parsed}


def test_parse_format() -> None:
    assert parse_format(b"a/b-c_1:uint64_t timestamp;other[4] x;") == Format(
        "a/b-c_1", (Field("uint64_t", None, "timestamp"), Field("other", 4, "x"))
    )


def test_last_semicolon_is_optional() -> None:
    assert parse_format(b"a:float x") == parse_format(b"a:float x;")


@pytest.mark.parametrize(
    ("text", "error"),
    [
        (b"", "no valid message name"),
        (b"a", "no valid message name"),
        (b":float x;", "no valid message name"),
        (b"a b:float x;", "no valid message name"),
        (b"float:float x;", "name of a basic type"),
        (b"a:", "invalid field"),
        (b"a:float x;;", "invalid field"),
        (b"a:float;", "invalid field"),
        (b"a:float  x;", "invalid field"),
        (b"a:float x-y;", "invalid field"),
        (b"a:float[] x;", "invalid field"),
        (b"a:float[-1] x;", "invalid field"),
        (b"a:float[999999] x;", "invalid field"),
        (b"a:float[0] x;", "length 0"),
        (b"a:float x;int8_t x;", "field name twice"),
        (b"a:float \xc3\xa7;", "not plain ASCII"),
    ],
)
def test_wrong_formats_are_refused(text: bytes, error: str) -> None:
    with pytest.raises(ULogError, match=error):
        parse_format(text)


def test_padding_keeps_offsets_but_has_no_field() -> None:
    known = formats("a:uint8_t x;uint8_t[3] _padding0;float y;uint8_t[5] _padding1;")

    layout = build_layouts(known, ["a"])["a"]

    assert layout.dtype.names == ("x", "y")
    assert layout.dtype.fields is not None
    assert layout.dtype.fields["y"][1] == 4
    assert layout.dtype.itemsize == 13
    assert layout.min_size == 8


def test_nested_padding_counts_for_the_outer_format() -> None:
    known = formats("a:b x;", "b:uint8_t y;uint8_t[3] _padding0;")

    layout = build_layouts(known, ["a"])["a"]

    assert (layout.min_size, layout.dtype.itemsize) == (4, 4)


@pytest.mark.parametrize(
    "texts",
    [
        ("a:a x;",),
        ("a:b[2] x;", "b:a[4] y;"),
        ("a:b x;", "b:c x;", "c:a x;"),
    ],
)
def test_circular_formats_are_refused(texts: tuple[str, ...]) -> None:
    known = formats(*texts)

    with pytest.raises(ULogError, match="in a circle: .* -> "):
        check_circles(known)
    with pytest.raises(ULogError, match="in a circle: .* -> "):
        build_layouts(known, ["a"])


def test_unknown_nested_type_is_refused_only_if_it_is_needed() -> None:
    known = formats("a:b x;", "b:missing y;", "c:float z;")

    assert list(build_layouts(known, ["c"])) == ["c"]
    with pytest.raises(ULogError, match="'b' uses unknown type 'missing'"):
        build_layouts(known, ["a"])


def test_format_larger_than_a_message_is_refused() -> None:
    known = formats("a:b[60000] x;", "b:c[60000] x;", "c:float y;")

    with pytest.raises(ULogError, match="larger than 65535 bytes"):
        build_layouts(known, ["a"])


def test_nesting_limit() -> None:
    def chain(levels: int) -> dict[str, Format]:
        texts = [f"f{i}:f{i + 1} x;" for i in range(levels)]
        return formats(*texts, f"f{levels}:float x;")

    assert build_layouts(chain(MAX_NESTING), ["f0"])["f0"].depth == MAX_NESTING
    with pytest.raises(ULogError, match="more than 100 levels"):
        build_layouts(chain(MAX_NESTING + 1), ["f0"])
    with pytest.raises(ULogError, match="more than 100 levels"):
        build_layouts(chain(5000), ["f0"])
