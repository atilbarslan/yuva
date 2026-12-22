"""Tests for reading whole ULog files."""

import struct

import numpy as np
import pytest
from ulog_builder import (
    FILES,
    FIXTURES,
    basic_file,
    data,
    default_parameter,
    flag_bits,
    fmt,
    header,
    info,
    message,
    multi_info,
    subscribe,
    tagged_text,
    text,
)

from yuva.ulog import TopicKey, ULogError, parse_ulog, read_ulog

CPU = fmt("cpu:uint64_t timestamp;float load;")
APPENDED = b"\x01" + bytes(7)


def times(log_bytes: bytes, name: str = "cpu", multi_id: int = 0) -> list[int]:
    topic = parse_ulog(log_bytes).topics[TopicKey(name, multi_id)]
    return [int(value) for value in topic["timestamp"]]


# Files in tests/fixtures


@pytest.mark.parametrize("name", FILES)
def test_fixture_files_match_the_builder(name: str) -> None:
    assert (FIXTURES / name).read_bytes() == FILES[name]()


def test_basic_file() -> None:
    log = read_ulog(FIXTURES / "basic.ulg")

    assert log.version == 1
    assert log.start_timestamp == 1000
    assert log.appended_offsets == ()
    assert list(log.topics) == [("gyro", 0), ("gyro", 1)]
    first, second = log.topics.values()
    assert first.dtype.names == ("timestamp", "xyz", "temperature")
    assert first["timestamp"].tolist() == [1000, 2000]
    assert first["xyz"].tolist() == [[0.5, -1.5, 2.0], [0.25, 0.0, -8.0]]
    assert first["temperature"].tolist() == [25, 26]
    assert second["timestamp"].tolist() == [1001]
    assert second["xyz"].tolist() == [[4.0, 5.0, 6.0]]
    assert second["temperature"].tolist() == [-10]


def test_nested_file() -> None:
    (topic,) = read_ulog(FIXTURES / "nested.ulg").topics.values()

    assert topic.dtype.names == ("timestamp", "escs")
    assert topic["escs"].dtype.names == ("rpm", "range")
    assert topic["timestamp"].tolist() == [1000, 2000]
    assert topic["escs"]["rpm"].tolist() == [[5000, 6000], [5001, 6001]]
    assert topic["escs"]["range"]["low"].tolist() == [[1, 3], [1, 3]]
    assert topic["escs"]["range"]["high"].tolist() == [[2, 4], [2, 4]]


def test_appended_file_drops_only_the_unfinished_message() -> None:
    log = read_ulog(FIXTURES / "appended.ulg")

    (topic,) = log.topics.values()
    assert topic["timestamp"].tolist() == [1000, 4000]
    assert topic["load"].tolist() == [0.25, 0.5]
    assert len(log.appended_offsets) == 1
    assert log.warnings == [
        "unfinished message at the end was dropped: 12 bytes (at byte 122)"
    ]


def test_file_written_byte_by_byte() -> None:
    """This file does not use the helper, so a wrong helper cannot hide an error."""
    log = parse_ulog(
        bytes.fromhex(
            "554c6f67011235 01 0a00000000000000"  # header, start time 10
            "1500 46"  # format message, 21 bytes: "t:uint64_t timestamp;"
            "743a 75696e7436345f74 20 74696d657374616d70 3b"
            "0400 41 02 0700 74"  # subscription: multi_id 2, msg_id 7, name "t"
            "0a00 44 0700 0102000000000000"  # data: msg_id 7, timestamp 0x0201
        )
    )

    assert log.start_timestamp == 10
    assert log.topics[TopicKey("t", 2)]["timestamp"].tolist() == [513]


# Header and flag bits


@pytest.mark.parametrize("content", [b"", b"ULog", b"PK\x03\x04" * 10])
def test_wrong_magic_is_refused(content: bytes) -> None:
    with pytest.raises(ULogError, match="not a ULog file"):
        parse_ulog(content)


def test_unfinished_header_is_refused() -> None:
    with pytest.raises(ULogError, match="inside the header"):
        parse_ulog(header()[:12])


def test_file_without_messages_has_no_topics() -> None:
    assert parse_ulog(header()).topics == {}


def test_version_and_start_time() -> None:
    log = parse_ulog(header(version=9, timestamp=2**63 + 1))

    assert (log.version, log.start_timestamp) == (9, 2**63 + 1)


def test_file_without_flag_bits() -> None:
    assert times(header() + CPU + subscribe("cpu") + data(0, "Qf", 5, 1.0)) == [5]


@pytest.mark.parametrize(
    ("incompat", "text"),
    [
        (b"\x02" + bytes(7), r"incompat_flags\[0\] bit 1"),
        (b"\x01" + bytes(6) + b"\x80", r"incompat_flags\[7\] bit 7"),
        (b"\x00\x01" + bytes(6), r"incompat_flags\[1\] bit 0"),
    ],
)
def test_unknown_incompat_bits_are_refused(incompat: bytes, text: str) -> None:
    with pytest.raises(ULogError, match=text):
        parse_ulog(header() + flag_bits(incompat=incompat, offsets=(59, 0, 0)))


def test_unknown_compat_bits_and_extra_bytes_are_ignored() -> None:
    flags = flag_bits(compat=b"\xff" * 8, extra=b"new")

    log_bytes = header() + flags + CPU + subscribe("cpu") + data(0, "Qf", 5, 1.0)

    assert times(log_bytes) == [5]


def test_short_flag_bits_are_refused() -> None:
    with pytest.raises(ULogError, match="39 bytes, but it needs 40"):
        parse_ulog(header() + message("B", bytes(39)))


def test_late_flag_bits_are_skipped() -> None:
    log = parse_ulog(header() + CPU + flag_bits())

    assert log.warnings == [
        "message was skipped: flag bits are not the first message (at byte 53)"
    ]


@pytest.mark.parametrize("version", [0, 1, 2])
def test_known_versions_give_no_warning(version: int) -> None:
    assert parse_ulog(header(version=version) + CPU).warnings == []


def test_unknown_version_is_read_with_a_warning() -> None:
    log = parse_ulog(header(version=9) + CPU)

    assert log.warnings == ["file has unknown format version 9"]


# Appended data


def test_two_appended_parts() -> None:
    body = CPU + subscribe("cpu") + data(0, "Qf", 1, 0.0) + b"\xff"
    second = data(0, "Qf", 2, 0.0) + b"\xff\xff"
    first_offset = len(header() + flag_bits() + body)
    offsets = (first_offset, first_offset + len(second), 0)

    log_bytes = header() + flag_bits(incompat=APPENDED, offsets=offsets) + body
    log_bytes += second + data(0, "Qf", 3, 0.0)

    assert times(log_bytes) == [1, 2, 3]
    assert parse_ulog(log_bytes).appended_offsets == offsets[:2]


def test_zero_offset_before_a_used_one_gives_a_warning() -> None:
    body = CPU + subscribe("cpu") + data(0, "Qf", 1, 0.0) + b"\xff"
    offset = len(header() + flag_bits() + body)
    flags = flag_bits(incompat=APPENDED, offsets=(0, offset, 0))

    log = parse_ulog(header() + flags + body + data(0, "Qf", 2, 0.0))

    assert log.appended_offsets == (offset,)
    assert log.topics[TopicKey("cpu")]["timestamp"].tolist() == [1, 2]
    assert log.warnings[0] == (
        f"offsets of appended data have a zero before a used one: [0, {offset}, 0]"
    )


def test_file_can_end_before_the_appended_data() -> None:
    flags = flag_bits(incompat=APPENDED, offsets=(5000, 6000, 0))

    log_bytes = header() + flags + CPU + subscribe("cpu") + data(0, "Qf", 5, 1.0)

    assert times(log_bytes) == [5]


def test_offsets_without_the_appended_bit_are_ignored() -> None:
    log_bytes = header() + flag_bits(offsets=(60, 0, 0)) + CPU + subscribe("cpu")

    assert times(log_bytes + data(0, "Qf", 5, 1.0)) == [5]


@pytest.mark.parametrize(
    ("offsets", "text"),
    [
        ((0, 0, 0), "all offsets are zero"),
        ((58, 0, 0), "not valid"),
        ((200, 100, 0), "not valid"),
        ((200, 200, 0), "not valid"),
    ],
)
def test_bad_offsets_are_refused(offsets: tuple[int, int, int], text: str) -> None:
    with pytest.raises(ULogError, match=text):
        parse_ulog(header() + flag_bits(incompat=APPENDED, offsets=offsets))


# Subscriptions and data


def test_every_cut_of_a_file_gives_data_or_a_clear_error() -> None:
    whole = basic_file()
    counts = []
    for length in range(len(whole) + 1):
        try:
            log = parse_ulog(whole[:length])
        except ULogError:
            assert length < len(header())
        else:
            counts.append(sum(map(len, log.topics.values())))

    assert counts == sorted(counts)
    assert set(counts) == {0, 1, 2, 3}


def test_records_are_sorted_by_time_and_ties_keep_the_file_order() -> None:
    log = parse_ulog(
        header()
        + CPU
        + subscribe("cpu")
        + data(0, "Qf", 30, 1.0)
        + data(0, "Qf", 10, 2.0)
        + data(0, "Qf", 30, 3.0)
        + data(0, "Qf", 20, 4.0)
    )

    (topic,) = log.topics.values()
    assert topic["timestamp"].tolist() == [10, 20, 30, 30]
    assert topic["load"].tolist() == [2.0, 4.0, 1.0, 3.0]
    assert not topic.flags.writeable
    assert log.warnings == [
        "records of topic 'cpu' (0) were not in time order, so they were sorted"
    ]


def test_topic_without_data_is_empty() -> None:
    (topic,) = parse_ulog(header() + CPU + subscribe("cpu")).topics.values()

    assert len(topic) == 0
    assert topic.dtype.names == ("timestamp", "load")


def test_new_msg_id_for_the_same_topic_continues_it() -> None:
    log_bytes = header() + CPU + subscribe("cpu", 0) + data(0, "Qf", 1, 0.0)
    log_bytes += subscribe("cpu", 1) + data(1, "Qf", 2, 0.0)

    assert times(log_bytes) == [1, 2]


GOOD = subscribe("cpu") + data(0, "Qf", 5, 1.0)


@pytest.mark.parametrize(
    ("before", "wrong", "text"),
    [
        (b"", data(3, "Qf", 1, 0.0), "msg_id 3 has no active subscription"),
        (b"", message("D", b"\x00"), "data message is too short"),
        (b"", message("A", bytes(3)), "subscription is too short"),
        (b"", message("A", bytes(3) + b"\xff"), "not ASCII"),
        (b"", subscribe("gps", 1), "'gps' has no format"),
        (fmt("b:float x;"), subscribe("b", 1), "'b' has no timestamp"),
        (fmt("b:uint32_t timestamp;"), subscribe("b", 1), "not a uint64_t"),
        (fmt("b:c x;"), subscribe("b", 1), "'b' uses unknown type 'c'"),
        (fmt("b:uint64_t timestamp;") + GOOD, subscribe("b"), "two subscriptions"),
        (GOOD, data(0, "Q", 1), "'cpu' has 8 bytes, but its format needs 12 to 12"),
        (GOOD, data(0, "Qfb", 1, 0.0, 1), "'cpu' has 13 bytes"),
        (b"", message("F", b"no colon"), "no valid message name"),
        (b"", message("I", b""), "key is empty"),
        (b"", message("I", b"\x09int8_t"), "key is not valid"),
        (b"", info("esc x", b"1"), "key is not valid"),
        (b"", info("int8_t x y", b"1"), "key is not valid"),
        (b"", info("float[0] x", b""), "'x' is an array of length 0"),
        (b"", multi_info("uint8_t[0] x", b""), "'x' is an array of length 0"),
        (b"", info("int32_t x", b"123"), "'x' has 3 bytes, but it needs 4"),
        (b"", multi_info("char[1] x", b"1", continued=2), "wrong is_continued"),
        (b"", info("double x", bytes(8), "P"), "not an int32_t or a float"),
        (b"", info("float[1] x", bytes(4), "P"), "not an int32_t or a float"),
        (b"", default_parameter(4, "float x", bytes(4)), "no known group"),
        (b"", text("8", 1, b"hi"), "unknown level 56"),
        (b"", message("L", b"6"), "text message is too short"),
        (b"", message("C", b"6"), "tagged text message is too short"),
        (b"", message("S", bytes(8)), "wrong content"),
        (b"", message("O", b"1"), "dropout message has 1 bytes"),
        (b"", message("R", b"123"), "unsubscription message has 3 bytes"),
        (b"", message("z", b"new"), "unknown message type 'z'"),
    ],
)
def test_wrong_message_is_skipped_with_a_warning(
    before: bytes, wrong: bytes, text: str
) -> None:
    start = header() + CPU + before
    after = subscribe("cpu") + data(0, "Qf", 7, 1.0)

    log = parse_ulog(start + wrong + after)

    assert int(log.topics[TopicKey("cpu")]["timestamp"][-1]) == 7
    (warning,) = log.warnings
    assert text in warning
    assert warning.endswith(f"(at byte {len(start)})")


def test_format_after_the_definitions_is_used_with_a_warning() -> None:
    late = fmt("b:uint64_t timestamp;")
    start = header() + CPU + GOOD

    log = parse_ulog(start + late + subscribe("b", 1) + data(1, "Q", 9))

    assert int(log.topics[TopicKey("b")]["timestamp"][0]) == 9
    assert log.warnings == [
        f"format 'b' is defined after the definitions section (at byte {len(start)})"
    ]


@pytest.mark.parametrize("ending", [text("6", 1, b"hi"), tagged_text("6", 2, 1, b"hi")])
def test_text_messages_end_the_definitions(ending: bytes) -> None:
    log = parse_ulog(header() + CPU + ending + fmt("b:uint64_t timestamp;"))

    (warning,) = log.warnings
    assert "format 'b' is defined after the definitions section" in warning


def test_default_parameter_is_allowed_after_the_definitions() -> None:
    value = struct.pack("<f", 0.5)

    log = parse_ulog(header() + CPU + GOOD + default_parameter(1, "float A", value))

    assert log.system_defaults == {"A": 0.5}
    assert log.warnings == []


def test_equal_warnings_are_counted() -> None:
    log = parse_ulog(header() + CPU + message("z", b"") * 3 + GOOD)

    assert log.warnings == [
        "message was skipped: unknown message type 'z' (3 times, first at byte 53)"
    ]


def test_second_definition_of_a_format_is_ignored() -> None:
    log_bytes = header() + CPU + fmt("cpu:uint64_t timestamp;") + GOOD

    assert times(log_bytes) == [5]
    assert "second definition of format 'cpu'" in parse_ulog(log_bytes).warnings[0]


@pytest.mark.parametrize("topic", [b"", subscribe("cpu"), subscribe("a")])
def test_circular_formats_are_refused(topic: bytes) -> None:
    circle = fmt("a:uint64_t timestamp;b x;") + fmt("b:a[4] y;")

    with pytest.raises(ULogError, match="in a circle"):
        parse_ulog(header() + CPU + circle + topic)


def test_repeated_equal_format_is_fine() -> None:
    log_bytes = header() + CPU + CPU + subscribe("cpu")

    assert times(log_bytes + data(0, "Qf", 1, 0.0)) == [1]


@pytest.mark.parametrize(
    ("name", "code", "value"),
    [
        ("int8_t", "b", -128),
        ("uint8_t", "B", 255),
        ("int16_t", "h", -(2**15)),
        ("uint16_t", "H", 2**16 - 2),
        ("int32_t", "i", -(2**31)),
        ("uint32_t", "I", 2**32 - 2),
        ("int64_t", "q", -(2**63)),
        ("uint64_t", "Q", 2**64 - 2),
        ("float", "f", 1.5),
        ("double", "d", 0.1),
        ("bool", "?", True),
        ("char", "c", b"x"),
    ],
)
def test_basic_types(name: str, code: str, value: int | float | bytes) -> None:
    """The byte before the value makes sure that it is not aligned."""
    log = parse_ulog(
        header()
        + fmt(f"t:uint64_t timestamp;uint8_t first;{name} value;{name}[2] pair;")
        + subscribe("t")
        + data(0, f"QB{code}{code}{code}", 1, 7, value, value, value)
    )

    (topic,) = log.topics.values()
    assert topic["value"].tolist() == [value]
    if name == "char":
        assert topic["pair"].tolist() == [b"xx"]
    else:
        assert topic["pair"].tolist() == [[value, value]]
        assert topic["value"].dtype.itemsize == struct.calcsize(f"<{code}")


def test_nan_stays_nan() -> None:
    log = parse_ulog(header() + CPU + subscribe("cpu") + data(0, "Qf", 1, float("nan")))

    (topic,) = log.topics.values()
    assert np.isnan(topic["load"]).tolist() == [True]


# Bool fields


FLAGS = fmt("inner:bool a;bool[2] b;") + fmt(
    "flags:uint64_t timestamp;bool on;inner[2] in;bool _padding0;uint8_t number;"
)


def flags_record(time: int, *values: int) -> bytes:
    return data(0, "Q9B", time, *values)


def test_bool_bytes_become_0_and_1() -> None:
    log = parse_ulog(
        header()
        + FLAGS
        + subscribe("flags")
        + flags_record(1, 70, 1, 0, 1, 0, 2, 255, 70, 70)
        + flags_record(2, 219, 0, 0, 0, 0, 0, 3, 70, 70)
        + flags_record(3, 0, 0, 0, 0, 3, 0, 0, 70, 70)
    )

    records = log.topics[TopicKey("flags")]
    assert records["on"].view("u1").tolist() == [1, 1, 0]
    assert records["in"]["a"].view("u1").tolist() == [[1, 0], [0, 0], [0, 1]]
    assert records["in"]["b"].view("u1").tolist() == [
        [[0, 1], [1, 1]],
        [[0, 0], [0, 1]],
        [[0, 0], [0, 0]],
    ]
    # Other types keep their value. Padding is not checked.
    assert records["number"].tolist() == [70, 70, 70]
    assert not records.flags.writeable
    assert log.warnings == [
        "bool field flags.on held 2 values other than 0 and 1; they were set to 1",
        "bool field flags.in.a held 1 value other than 0 and 1; it was set to 1",
        "bool field flags.in.b held 3 values other than 0 and 1; they were set to 1",
    ]


def test_bool_bytes_are_corrected_in_sorted_records() -> None:
    log = parse_ulog(
        header()
        + fmt("flags:uint64_t timestamp;bool on;")
        + subscribe("flags", multi_id=1)
        + data(0, "QB", 2, 70)
        + data(0, "QB", 1, 0)
    )

    records = log.topics[TopicKey("flags", 1)]
    assert records["on"].view("u1").tolist() == [0, 1]
    assert not records.flags.writeable
    assert "bool field flags (1).on held 1 value " in log.warnings[1]


def test_good_bool_fields_are_not_copied() -> None:
    log = parse_ulog(
        header()
        + fmt("flags:uint64_t timestamp;bool on;")
        + subscribe("flags")
        + data(0, "QB", 1, 1)
    )

    records = log.topics[TopicKey("flags")]
    assert not records.flags.owndata
    assert not records.flags.writeable
    assert log.warnings == []
