"""Tests for messages other than logged data and for damaged files."""

import struct

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from ulog_builder import (
    FILES,
    FIXTURES,
    data,
    default_parameter,
    dropout,
    flag_bits,
    fmt,
    full_file,
    header,
    info,
    message,
    multi_info,
    subscribe,
    sync,
    text,
    unsubscribe,
)

from yuva.info import describe
from yuva.ulog import (
    LogText,
    ParameterChange,
    TopicKey,
    ULog,
    ULogError,
    parse_ulog,
    read_ulog,
)

CPU = fmt("cpu:uint64_t timestamp;float load;") + subscribe("cpu")


def record(timestamp: int) -> bytes:
    return data(0, "Qf", timestamp, 1.0)


def times(log: ULog, name: str = "cpu") -> list[int]:
    return [int(value) for value in log.topics[TopicKey(name)]["timestamp"]]


def test_full_file() -> None:
    log = read_ulog(FIXTURES / "full.ulg")

    assert log.info == {
        "sys_name": "PX4",
        "ver_sw": "7f65e01",
        "ver_sw_release": 0x010E03FF,
        "time_ref_utc": -3600,
    }
    assert log.multi_info == {"boot_log": ["start\n", "end"]}
    assert log.parameters == {"SYS_AUTOSTART": 4001, "MPC_XY_P": 0.5}
    assert log.changed_parameters == [
        ParameterChange("MPC_XY_P", 1.0, not_before=1_500_000, not_after=1_600_000)
    ]
    assert log.system_defaults == {"MPC_XY_P": 0.75, "SYS_AUTOSTART": 0}
    assert log.configuration_defaults == {"SYS_AUTOSTART": 0}
    assert log.texts == [
        LogText(1_100_000, 6, "Takeoff detected"),
        LogText(1_600_000, 4, "Low link quality", tag=2),
    ]
    assert log.dropouts == [20, 5]
    assert times(log) == [1_000_000, 2_000_000, 3_500_000]
    assert times(log, "battery") == [1_500_000]
    assert log.warnings == []


# Single messages


@pytest.mark.parametrize(
    ("key", "raw", "value"),
    [
        ("uint8_t[3] x", b"\x01\x02\x03", [1, 2, 3]),
        ("float[1] x", struct.pack("<f", 0.5), [0.5]),
        ("double x", struct.pack("<d", 0.1), 0.1),
        ("bool x", b"\x01", True),
        ("char x", b"a", "a"),
        ("char[0] x", b"", ""),
        ("char[2] x", "\u00e7".encode(), "\u00e7"),
        ("char[2] x", b"a\xff", "a\ufffd"),
        ("int64_t a-b/c", struct.pack("<q", -5), -5),
    ],
)
def test_information_values(key: str, raw: bytes, value: object) -> None:
    log = parse_ulog(header() + info(key, raw))

    assert list(log.info.values()) == [value]
    assert log.warnings == []


def test_repeated_information_uses_the_last_value() -> None:
    log = parse_ulog(header() + info("int8_t x", b"\x01") + info("int8_t x", b"\x02"))

    assert log.info == {"x": 2}
    assert "'x' has two values" in log.warnings[0]


def test_multi_information_joins_text_that_is_cut_inside_a_character() -> None:
    first, second = "\u00e7".encode()[:1], "\u00e7".encode()[1:]
    log = parse_ulog(
        header()
        + multi_info("char[1] x", first)
        + multi_info("char[1] x", second, continued=1)
        + multi_info("uint8_t[2] y", b"\x01\x02")
        + multi_info("uint8_t[1] y", b"\x03", continued=1)
    )

    assert log.multi_info == {"x": ["\u00e7"], "y": [[1, 2, 3]]}


def test_continued_entry_without_a_start_is_kept_with_a_warning() -> None:
    log = parse_ulog(header() + multi_info("char[1] x", b"a", continued=1))

    assert log.multi_info == {"x": ["a"]}
    assert "'x' continues an entry that is missing" in log.warnings[0]


def test_default_parameters_belong_to_their_groups() -> None:
    log = parse_ulog(
        header()
        + default_parameter(1, "int32_t A", struct.pack("<i", 1))
        + default_parameter(2, "int32_t A", struct.pack("<i", 2))
    )

    assert (log.system_defaults, log.configuration_defaults) == ({"A": 1}, {"A": 2})


@pytest.mark.parametrize("first", [subscribe("cpu"), text("6", 1, b"hi")])
def test_parameters_after_the_definitions_are_changes(first: bytes) -> None:
    value = struct.pack("<f", 0.5)
    formats = fmt("cpu:uint64_t timestamp;float load;")

    log = parse_ulog(
        header()
        + formats
        + info("float A", value, "P")
        + first
        # The same value again is still a change message.
        + info("float A", value, "P")
    )

    assert log.parameters == {"A": 0.5}
    assert [change[:2] for change in log.changed_parameters] == [("A", 0.5)]


def changes(*messages: bytes) -> list[tuple[object, ...]]:
    log = parse_ulog(header() + CPU + b"".join(messages))
    return [change[1:] for change in log.changed_parameters]


def change(value: int) -> bytes:
    return info("int32_t A", struct.pack("<i", value), "P")


def test_time_limits_of_parameter_changes() -> None:
    assert changes(
        change(1),  # no message with a time before it
        record(10),
        change(2),
        dropout(5),  # has no time
        change(3),
        text("6", 20, b"hi"),
        change(4),
        record(30),
        record(40),
        change(5),  # no message with a time after it
    ) == [(1, None, 10), (2, 10, 20), (3, 10, 20), (4, 20, 30), (5, 40, None)]


def test_time_limits_can_be_in_the_wrong_order() -> None:
    """The writer stored the second record too late."""
    assert changes(record(50), change(1), record(40)) == [(1, 50, 40)]


def test_time_limits_reach_into_appended_data() -> None:
    body = CPU + record(10) + change(1) + b"\xff"
    offset = len(header() + flag_bits() + body)
    flags = flag_bits(incompat=b"\x01" + bytes(7), offsets=(offset, 0, 0))

    log = parse_ulog(header() + flags + body + change(2) + record(20))

    assert [c[1:] for c in log.changed_parameters] == [(1, 10, 20), (2, 10, 20)]


def test_time_limits_use_the_place_of_the_timestamp() -> None:
    log = parse_ulog(
        header()
        + fmt("late:uint8_t x;uint64_t timestamp;")
        + subscribe("late")
        + data(0, "BQ", 7, 10)
        + change(1)
        + data(0, "BQ", 7, 20)
    )

    assert log.changed_parameters == [ParameterChange("A", 1, 10, 20)]


def test_data_after_an_unsubscription_is_skipped() -> None:
    log = parse_ulog(header() + CPU + record(1) + unsubscribe(0) + record(2))

    assert times(log) == [1]
    assert "msg_id 0 has no active subscription" in log.warnings[0]


def test_unsubscription_without_a_subscription() -> None:
    log = parse_ulog(header() + unsubscribe(7))

    assert log.warnings == [
        "unsubscription of msg_id 7 has no subscription (at byte 16)"
    ]


# Damaged files


def test_damaged_file() -> None:
    log = read_ulog(FIXTURES / "damaged.ulg")

    assert times(log) == [1000, 4000]
    assert log.warnings == [
        "file is damaged: 34 bytes were skipped (at byte 122)",
        "unfinished message at the end was dropped: 14 bytes (at byte 184)",
    ]


def test_good_messages_after_a_wrong_one_are_kept_without_a_sync() -> None:
    """The size of the wrong message is right, so the reader keeps its place."""
    log = parse_ulog(header() + CPU + record(1) + message("z", b"x") + record(2))

    assert times(log) == [1, 2]


def test_several_wrong_messages_in_a_row() -> None:
    wrong = message("z", b"x") + message("y", b"") + data(9, "Q", 1)

    log = parse_ulog(header() + CPU + record(1) + wrong + record(2) + sync())

    assert times(log) == [1, 2]
    assert len(log.warnings) == 3


@pytest.mark.parametrize("extra", [1, 10, 11, 16])
def test_text_with_a_wrong_size_does_not_hide_the_sync_message(extra: int) -> None:
    """The text would swallow a part of the sync message or all of it."""
    damaged = bytearray(text("6", 1, b"hello"))
    damaged[0] += extra

    log = parse_ulog(header() + CPU + bytes(damaged) + sync() + record(2) + record(3))

    assert times(log) == [2, 3]
    assert log.texts == []


def test_damage_without_a_later_sync_message() -> None:
    log = parse_ulog(header() + CPU + record(1) + b"\x01\x00\xff" * 5 + record(2))

    assert times(log) == [1]
    assert (
        "has no later synchronization message: 32 bytes were skipped"
        in (log.warnings[0])
    )


def test_block_of_zero_bytes_is_skipped_in_one_step() -> None:
    """A log from a real drone ended with 9 MB of zero bytes."""
    log = parse_ulog(header() + CPU + record(1) + bytes(30_000_000) + record(2))

    assert times(log) == [1, 2]
    assert log.warnings == ["block of 30000000 zero bytes was skipped (at byte 79)"]


@pytest.mark.parametrize("count", [1, 2, 3, 4, 5, 6])
def test_file_that_ends_with_zero_bytes(count: int) -> None:
    log = parse_ulog(header() + CPU + record(1) + bytes(count))

    assert times(log) == [1]
    assert len(log.warnings) == 1


def test_damage_does_not_reach_into_appended_data() -> None:
    body = CPU + record(1) + b"\xff" * 7
    offset = len(header() + flag_bits() + body)
    flags = flag_bits(incompat=b"\x01" + bytes(7), offsets=(offset, 0, 0))

    assert times(parse_ulog(header() + flags + body + record(2))) == [1, 2]


def test_many_unknown_messages_take_linear_time() -> None:
    """A check of all later messages for each message would take hours here."""
    log = parse_ulog(header() + CPU + message("z", b"") * 200_000 + record(1))

    assert times(log) == [1]


# Random damage. The reader must return a log or raise a ULogError.

ALL_FILES = st.sampled_from([build() for build in FILES.values()])


def check(content: bytes) -> None:
    try:
        log = parse_ulog(content)
    except ULogError as error:
        assert str(error)
        return
    for records in log.topics.values():
        assert (records["timestamp"][1:] >= records["timestamp"][:-1]).all()
        records.tolist()
    assert describe(log)


@given(content=ALL_FILES, cut=st.integers(0, 1000))
def test_cut_files(content: bytes, cut: int) -> None:
    check(content[:cut])


@settings(max_examples=1000)
@given(
    content=ALL_FILES,
    changes=st.lists(st.tuples(st.integers(16, 1000), st.integers(0, 255)), max_size=8),
)
def test_changed_bytes(content: bytes, changes: list[tuple[int, int]]) -> None:
    damaged = bytearray(content)
    for position, value in changes:
        damaged[16 + position % (len(content) - 16)] = value
    check(bytes(damaged))


@settings(max_examples=500)
@given(
    content=ALL_FILES,
    position=st.integers(16, 1000),
    removed=st.integers(0, 40),
    inserted=st.binary(max_size=40),
)
def test_removed_and_inserted_bytes(
    content: bytes, position: int, removed: int, inserted: bytes
) -> None:
    check(content[:position] + inserted + content[position + removed :])


@settings(max_examples=500)
@given(
    st.lists(
        st.one_of(
            st.builds(message, st.sampled_from("FIMPQARDLCSOB"), st.binary()),
            st.binary(max_size=20),
            st.sampled_from([CPU, record(1), sync(), dropout(1)]),
        ),
        max_size=30,
    )
)
def test_random_messages(parts: list[bytes]) -> None:
    check(header() + b"".join(parts))


@given(st.binary(max_size=200))
def test_random_bytes(content: bytes) -> None:
    check(content)


@given(damage=st.binary(max_size=60))
def test_records_after_the_next_sync_message_survive(damage: bytes) -> None:
    start = header() + CPU + record(1)

    log = parse_ulog(start + damage + sync() + record(1000) + record(2000))

    assert times(log)[-2:] == [1000, 2000]


@settings(max_examples=300)
@given(data=st.data())
def test_damage_in_one_message_keeps_the_rest_of_the_full_file(
    data: st.DataObject,
) -> None:
    """One changed byte before the sync message cannot reach behind it."""
    content = bytearray(full_file())
    first = content.index(b"Takeoff") - 12
    position = data.draw(st.integers(first, content.index(sync()) - 1))
    content[position] = data.draw(st.integers(0, 255))

    log = parse_ulog(bytes(content))

    assert times(log)[-2:] == [2_000_000, 3_500_000]
    assert log.dropouts == [20, 5]
