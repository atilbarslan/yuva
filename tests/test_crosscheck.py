"""Tests that compare our reader with pyulog.

The tests with the "realdata" mark read the logs in data/. They are skipped if the
logs are not there, for example in CI. scripts/download_logs.py downloads them.
"""

import io
import struct
from pathlib import Path

import pytest
from crosscheck import DATA_FOLDER, Comparison, compare
from download_logs import ListedLog, read_list
from pyulog import ULog as PyULog
from ulog_builder import (
    FILES,
    FIXTURES,
    data,
    flag_bits,
    fmt,
    header,
    info,
    multi_info,
    subscribe,
    text,
)

from yuva.ulog import parse_ulog


def compare_bytes(content: bytes, other: bytes | None = None) -> Comparison:
    """Compare both readers. With other, pyulog reads a different file."""
    theirs = PyULog(io.BytesIO(content if other is None else other))
    return compare(parse_ulog(content), theirs)


# pyulog drops more data than our reader in the damaged file, so the results differ.
@pytest.mark.parametrize("name", sorted(FILES.keys() - {"damaged.ulg"}))
def test_fixture_files(name: str) -> None:
    result = compare_bytes((FIXTURES / name).read_bytes())

    assert result.differences == []
    assert result.fields > 0
    assert result.values > 0


TYPES = fmt(
    "t:uint64_t timestamp;char[3] s;bool b;char c;uint8_t[2] _padding0;float[2] f;"
)
RECORD = data(0, "Q3s?c2xff", 9, b"ab", True, b"x", 1.0, float("nan"))


def test_different_forms_are_counted_and_are_not_differences() -> None:
    result = compare_bytes(
        header()
        + flag_bits()
        + TYPES
        + info("uint8_t[3] numbers", b"\x01\x02\x03")
        + info("char[2] broken", b"a\xff")
        + multi_info("char[1] m", b"a")
        + multi_info("char[1] m", b"b", continued=1)
        + subscribe("t", 0)
        + subscribe("t", 1, multi_id=1)
        + data(0, "Q3s?c2xff", 9000, b"ab", True, b"x", 1.0, float("nan"))
        + data(0, "Q3s?c2xff", 5000, b"abc", False, b"y", 1.0, 2.0)
        + text("6", 6000, b"hi")
        + info("int32_t A", b"\x01\x00\x00\x00", "P")
        + subscribe("t", 2)
        + data(2, "Q3s?c2xff", 11_000, b"abc", False, b"y", 1.0, 2.0)
    )

    assert result.differences == []
    assert result.fields == 8
    assert dict(result.forms) == {
        "empty": 1,
        "split topic": 1,
        "order": 1,
        "char": 4,
        "bool": 1,
        "padding": 2,
        "array": 1,
        "text": 1,
        "multi info": 1,
        "level": 1,
        "change time": 1,
    }
    assert (result.changes, result.changes_inside) == (1, 1)


START = header() + flag_bits() + TYPES + subscribe("t") + RECORD


@pytest.mark.parametrize(
    ("ours", "theirs"),
    [
        (RECORD, data(0, "Q3s?c2xff", 9, b"ab", True, b"x", 1.0, 2.0)),
        (RECORD, data(0, "Q3s?c2xff", 9, b"ac", True, b"x", 1.0, float("nan"))),
        (RECORD, data(0, "Q3s?c2xff", 9, b"ab", False, b"x", 1.0, float("nan"))),
        (RECORD, b""),
        (text("6", 1, b"hi"), text("5", 1, b"hi")),
        (text("6", 1, b"hi"), text("6", 2, b"hi")),
        (text("6", 1, b"hi"), b""),
        (info("char[2] a", b"hi"), info("char[2] a", b"ho")),
        (info("uint8_t[2] a", b"\x01\x02"), info("uint8_t[2] a", b"\x01\x03")),
        (info("int8_t a", b"\x01"), b""),
        (multi_info("char[1] a", b"a"), multi_info("char[1] a", b"b")),
        (
            info("float A", struct.pack("<f", 1), "P"),
            info("float A", struct.pack("<f", 2), "P"),
        ),
        (
            info("float A", struct.pack("<f", 1), "P"),
            info("int32_t A", struct.pack("<i", 1), "P"),
        ),
        (b"\x02\x00O\x05\x00", b"\x02\x00O\x06\x00"),
    ],
)
def test_real_differences_are_reported(ours: bytes, theirs: bytes) -> None:
    """The two readers get different files here."""
    assert compare_bytes(START + ours, START + theirs).differences


@pytest.mark.realdata
@pytest.mark.parametrize("log", read_list(), ids=lambda log: log.log_id[:8])
def test_real_log(log: ListedLog) -> None:
    path = DATA_FOLDER / f"{log.log_id}.ulg"
    if not path.exists():
        pytest.skip("the log is not in data/")
    content = Path(path).read_bytes()

    result = compare_bytes(content)

    assert result.differences == []
    assert result.fields > 0
