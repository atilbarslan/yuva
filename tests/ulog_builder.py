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


def basic_file() -> bytes:
    """Two instances of one topic with an array. Other messages lie between them."""
    return b"".join(
        [
            header(),
            flag_bits(),
            fmt("gyro:uint64_t timestamp;float[3] xyz;int8_t temperature;"),
            message("I", b"\x10char[3] sys_name" + b"PX4"),
            subscribe("gyro", msg_id=0, multi_id=0),
            subscribe("gyro", msg_id=1, multi_id=1),
            data(0, "Q3fb", 1000, 0.5, -1.5, 2.0, 25),
            data(1, "Q3fb", 1001, 4.0, 5.0, 6.0, -10),
            message("O", b"\x05\x00"),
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


FILES = {
    "basic.ulg": basic_file,
    "nested.ulg": nested_file,
    "appended.ulg": appended_file,
}


if __name__ == "__main__":
    FIXTURES.mkdir(parents=True, exist_ok=True)
    for name, build in FILES.items():
        (FIXTURES / name).write_bytes(build())
        print(f"wrote {FIXTURES / name}")
