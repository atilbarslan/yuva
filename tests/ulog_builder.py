"""Small helper that builds ULog bytes for the tests.

It is not a ULog writer. It does not check its input, so tests can also build
broken files with it. To write the files in tests/fixtures/ulog again, run:

    python tests/ulog_builder.py
"""

import struct
from pathlib import Path

FIXTURES = Path(__file__).parent / "fixtures" / "ulog"


def header(version: int = 1, timestamp: int = 1000) -> bytes:
    return b"ULog\x01\x12\x35" + struct.pack("<BQ", version, timestamp)


def message(kind: str, payload: bytes) -> bytes:
    return struct.pack("<HB", len(payload), ord(kind)) + payload


def flag_bits(
    compat: bytes = bytes(8),
    incompat: bytes = bytes(8),
    offsets: tuple[int, int, int] = (0, 0, 0),
    extra: bytes = b"",
) -> bytes:
    return message("B", compat + incompat + struct.pack("<3Q", *offsets) + extra)


def fmt(text: str) -> bytes:
    return message("F", text.encode())


def subscribe(name: str, msg_id: int = 0, multi_id: int = 0) -> bytes:
    return message("A", struct.pack("<BH", multi_id, msg_id) + name.encode())


def data(msg_id: int, layout: str, *values: int | float | bytes) -> bytes:
    """Build a data message. The layout uses the codes of the struct module."""
    return message("D", struct.pack(f"<H{layout}", msg_id, *values))


def info(key: str, value: bytes, kind: str = "I") -> bytes:
    """Build an information message. With kind "P" it is a parameter."""
    return message(kind, bytes([len(key)]) + key.encode() + value)


def multi_info(key: str, value: bytes, continued: int = 0) -> bytes:
    return message("M", bytes([continued, len(key)]) + key.encode() + value)


def default_parameter(groups: int, key: str, value: bytes) -> bytes:
    return message("Q", bytes([groups, len(key)]) + key.encode() + value)


def text(level: str, timestamp: int, content: bytes) -> bytes:
    return message("L", struct.pack("<cQ", level.encode(), timestamp) + content)


def tagged_text(level: str, tag: int, timestamp: int, content: bytes) -> bytes:
    head = struct.pack("<cHQ", level.encode(), tag, timestamp)
    return message("C", head + content)


def sync() -> bytes:
    return message("S", bytes.fromhex("2f731320250cbb12"))


def dropout(milliseconds: int) -> bytes:
    return message("O", struct.pack("<H", milliseconds))


def unsubscribe(msg_id: int) -> bytes:
    return message("R", struct.pack("<H", msg_id))


def basic_file() -> bytes:
    """Two instances of one topic with an array. Other messages lie between them."""
    return b"".join(
        [
            header(),
            flag_bits(),
            fmt("gyro:uint64_t timestamp;float[3] xyz;int8_t temperature;"),
            info("char[3] sys_name", b"PX4"),
            subscribe("gyro", msg_id=0, multi_id=0),
            subscribe("gyro", msg_id=1, multi_id=1),
            data(0, "Q3fb", 1000, 0.5, -1.5, 2.0, 25),
            data(1, "Q3fb", 1001, 4.0, 5.0, 6.0, -10),
            dropout(5),
            data(0, "Q3fb", 2000, 0.25, 0.0, -8.0, 26),
        ]
    )


def nested_file() -> bytes:
    """Nested formats that are used before they are defined. All have padding."""
    return b"".join(
        [
            header(),
            flag_bits(),
            fmt("esc_status:uint64_t timestamp;esc[2] escs;uint8_t[3] _padding0;"),
            fmt("esc:uint16_t rpm;limits range;uint8_t[1] _padding0;"),
            fmt("limits:uint8_t low;uint8_t high;"),
            subscribe("esc_status"),
            # The writer leaves out the last padding but keeps the nested one.
            data(0, "QHBBxHBBx", 1000, 5000, 1, 2, 6000, 3, 4),
            data(0, "QHBBxHBBx3x", 2000, 5001, 1, 2, 6001, 3, 4),
        ]
    )


def appended_file() -> bytes:
    """A log that stops inside a message. More data was appended after that."""
    definitions = fmt("cpu:uint64_t timestamp;float load;") + subscribe("cpu")
    unfinished = data(0, "Qf", 3000, 0.75)[:-5]
    body = definitions + data(0, "Qf", 1000, 0.25) + unfinished
    offset = len(header()) + len(flag_bits()) + len(body)
    flags = flag_bits(incompat=b"\x01" + bytes(7), offsets=(offset, 0, 0))
    return header() + flags + body + data(0, "Qf", 4000, 0.5)


def full_file() -> bytes:
    """All message types of the specification."""
    return b"".join(
        [
            header(timestamp=1_000_000),
            flag_bits(compat=b"\x01" + bytes(7)),
            fmt("cpu:uint64_t timestamp;float load;"),
            fmt("battery:uint64_t timestamp;float voltage;"),
            info("char[3] sys_name", b"PX4"),
            info("char[7] ver_sw", b"7f65e01"),
            info("uint32_t ver_sw_release", struct.pack("<I", 0x010E03FF)),
            info("int32_t time_ref_utc", struct.pack("<i", -3600)),
            multi_info("char[4] boot_log", b"star"),
            multi_info("char[2] boot_log", b"t\n", continued=1),
            multi_info("char[3] boot_log", b"end"),
            info("int32_t SYS_AUTOSTART", struct.pack("<i", 4001), "P"),
            info("float MPC_XY_P", struct.pack("<f", 0.5), "P"),
            default_parameter(1, "float MPC_XY_P", struct.pack("<f", 0.75)),
            default_parameter(3, "int32_t SYS_AUTOSTART", struct.pack("<i", 0)),
            subscribe("cpu", msg_id=0),
            subscribe("battery", msg_id=1),
            data(0, "Qf", 1_000_000, 0.25),
            text("6", 1_100_000, b"Takeoff detected"),
            sync(),
            data(1, "Qf", 1_500_000, 16.5),
            info("float MPC_XY_P", struct.pack("<f", 1.0), "P"),
            tagged_text("4", 2, 1_600_000, b"Low link quality"),
            dropout(20),
            data(0, "Qf", 2_000_000, 0.5),
            unsubscribe(1),
            dropout(5),
            data(0, "Qf", 3_500_000, 0.75),
        ]
    )


def damaged_file() -> bytes:
    """A message with a wrong size hides the next ones. A sync message follows."""
    damaged = bytearray(data(0, "Qf", 2000, 0.5))
    damaged[0] = 0xFF
    return b"".join(
        [
            header(),
            flag_bits(),
            fmt("cpu:uint64_t timestamp;float load;"),
            subscribe("cpu"),
            data(0, "Qf", 1000, 0.25),
            bytes(damaged),
            data(0, "Qf", 3000, 0.75),
            sync(),
            data(0, "Qf", 4000, 1.0),
            data(0, "Qf", 5000, 1.25)[:-3],
        ]
    )


FILES = {
    "basic.ulg": basic_file,
    "nested.ulg": nested_file,
    "appended.ulg": appended_file,
    "full.ulg": full_file,
    "damaged.ulg": damaged_file,
}


if __name__ == "__main__":
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, build in FILES.items():
        (FIXTURES / name).write_bytes(build())
        print(f"wrote {FIXTURES / name}")
