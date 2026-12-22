"""Read a ULog file into NumPy arrays."""

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from itertools import pairwise
from os import PathLike
from pathlib import Path
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

from yuva.ulog.errors import ULogError
from yuva.ulog.formats import Format, Layout, build_layouts, parse_format

# Spec section "Header Section": file magic, version and start time.
MAGIC = b"ULog\x01\x12\x35"
HEADER = struct.Struct("<7sBQ")
# Spec section "Definition & Data Section Message Header": size and type.
MESSAGE_HEADER = struct.Struct("<HB")
# Spec section "'B': Flag Bits Message".
FLAG_BITS = struct.Struct("<8s8s3Q")
DATA_APPENDED = 0x01
# Spec section "'A': Subscription Message": multi_id and msg_id.
SUBSCRIPTION = struct.Struct("<BH")
# Spec section "'D': Logged Data Message": msg_id.
DATA_HEADER = struct.Struct("<H")

Records = NDArray[np.void]


class TopicKey(NamedTuple):
    """The name of a message and the number of its instance."""

    name: str
    multi_id: int = 0


class Message(NamedTuple):
    """The type of a message and the place of its content in the file."""

    type: int
    start: int
    end: int


@dataclass(frozen=True)
class ULog:
    """The content of a ULog file.

    Each topic is a structured array with one record per logged message. The
    records are sorted by time. Nested formats are nested records. The arrays are
    read only.
    """

    version: int
    start_timestamp: int
    """Start of logging in microseconds."""
    appended_offsets: tuple[int, ...]
    """Places in the file where data was appended later, for example after a crash."""
    topics: dict[TopicKey, Records]


def read_ulog(path: str | PathLike[str]) -> ULog:
    """Read a ULog file. The whole file is loaded into memory."""
    return parse_ulog(Path(path).read_bytes())


def parse_ulog(data: bytes) -> ULog:
    """Read the content of a ULog file from memory."""
    version, start_timestamp = _read_header(data)
    start, offsets = _read_flag_bits(data)

    formats: dict[str, Format] = {}
    keys: dict[int, TopicKey] = {}
    payloads: dict[TopicKey, list[bytes]] = {}
    # Two subscriptions with the same key share one list.
    payloads_by_id: dict[int, list[bytes]] = {}

    for kind, begin, end in _walk(data, start, offsets):
        if kind == ord("D"):
            if end - begin < DATA_HEADER.size:
                raise ULogError(f"data message at byte {begin} is too short")
            (msg_id,) = DATA_HEADER.unpack_from(data, begin)
            target = payloads_by_id.get(msg_id)
            if target is None:
                raise ULogError(
                    f"data message at byte {begin} uses msg_id {msg_id}, "
                    "which has no subscription"
                )
            target.append(data[begin + DATA_HEADER.size : end])
        elif kind == ord("F"):
            fmt = parse_format(data[begin:end])
            if formats.setdefault(fmt.name, fmt) != fmt:
                raise ULogError(f"format {fmt.name!r} has two different definitions")
        elif kind == ord("A"):
            msg_id, key = _read_subscription(data, begin, end)
            if keys.setdefault(msg_id, key) != key:
                raise ULogError(f"msg_id {msg_id} is used by two subscriptions")
            payloads_by_id[msg_id] = payloads.setdefault(key, [])
        elif kind == ord("B"):
            raise ULogError(
                f"flag bits message at byte {begin} is not the first message"
            )
        # Other message types are skipped.

    for key in payloads:
        if key.name not in formats:
            raise ULogError(f"subscription to {key.name!r} has no format")
    layouts = build_layouts(formats, {key.name for key in payloads})
    topics = {
        key: _build_records(key, layouts[key.name], chunks)
        for key, chunks in payloads.items()
    }
    return ULog(version, start_timestamp, offsets, topics)


def _read_header(data: bytes) -> tuple[int, int]:
    """Read the version and the start time."""
    if not data.startswith(MAGIC):
        raise ULogError("not a ULog file: the first 7 bytes are wrong")
    if len(data) < HEADER.size:
        raise ULogError(f"file ends inside the header: it has only {len(data)} bytes")
    _, version, start_timestamp = HEADER.unpack_from(data)
    return version, start_timestamp


def _read_flag_bits(data: bytes) -> tuple[int, tuple[int, ...]]:
    """Read the flag bits if the file has them.

    Return the place of the next message and the offsets of appended data.
    Files of version 1 have no flag bits.
    """
    start = HEADER.size
    first = next(_messages(data, start, len(data)), None)
    if first is None or first.type != ord("B"):
        return start, ()
    if first.end - first.start < FLAG_BITS.size:
        raise ULogError(
            f"flag bits message has {first.end - first.start} bytes, "
            f"but it needs {FLAG_BITS.size}"
        )

    # Unknown compat flags are safe to ignore. So are extra bytes at the end.
    _, incompat_flags, *offsets = FLAG_BITS.unpack_from(data, first.start)
    unknown = [
        f"incompat_flags[{index}] bit {bit}"
        for index, value in enumerate(incompat_flags)
        for bit in range(8)
        if value >> bit & 1 and (index, 1 << bit) != (0, DATA_APPENDED)
    ]
    if unknown:
        raise ULogError(
            "log uses features that this reader does not know: " + ", ".join(unknown)
        )

    if not incompat_flags[0] & DATA_APPENDED:
        return first.end, ()
    used = tuple(offset for offset in offsets if offset)
    if not used:
        raise ULogError("log should have appended data, but all offsets are zero")
    if any(later <= earlier for earlier, later in pairwise((first.end - 1, *used))):
        raise ULogError(f"offsets of appended data are not valid: {used}")
    return first.end, used


def _walk(data: bytes, start: int, offsets: tuple[int, ...]) -> Iterator[Message]:
    """Yield all messages, including the ones in appended data.

    The log can stop in the middle of a message before each offset. For this
    reason, each part is read on its own.
    """
    size = len(data)
    for begin, end in pairwise((start, *offsets, size)):
        yield from _messages(data, begin, min(end, size))


def _messages(data: bytes, start: int, end: int) -> Iterator[Message]:
    """Yield the messages between two places. Drop an unfinished last message."""
    header_size = MESSAGE_HEADER.size
    unpack = MESSAGE_HEADER.unpack_from
    while start + header_size <= end:
        size, kind = unpack(data, start)
        start += header_size
        if start + size > end:
            return
        yield Message(kind, start, start + size)
        start += size


def _read_subscription(data: bytes, begin: int, end: int) -> tuple[int, TopicKey]:
    """Read the msg_id and the topic of a subscription."""
    if end - begin <= SUBSCRIPTION.size:
        raise ULogError(f"subscription message at byte {begin} is too short")
    multi_id, msg_id = SUBSCRIPTION.unpack_from(data, begin)
    name = data[begin + SUBSCRIPTION.size : end]
    try:
        return msg_id, TopicKey(name.decode("ascii"), multi_id)
    except UnicodeDecodeError as error:
        raise ULogError(f"subscription name is not ASCII text: {name!r}") from error


def _build_records(key: TopicKey, layout: Layout, chunks: list[bytes]) -> Records:
    """Turn the logged bytes of one topic into a sorted array."""
    dtype = layout.dtype
    timestamp = dtype.fields and dtype.fields.get("timestamp")
    if not timestamp or timestamp[0] != np.dtype("<u8"):
        raise ULogError(f"topic {key.name!r} has no uint64_t timestamp field")

    sizes = set(map(len, chunks))
    for size in sizes:
        if not layout.min_size <= size <= dtype.itemsize:
            raise ULogError(
                f"topic {key.name!r} has a data message with {size} bytes, "
                f"but its format needs {layout.min_size} to {dtype.itemsize}"
            )
    if sizes - {dtype.itemsize}:
        # The writer left out the padding at the end.
        chunks = [chunk.ljust(dtype.itemsize, b"\0") for chunk in chunks]

    records: Records = np.frombuffer(b"".join(chunks), dtype=dtype)
    times = records["timestamp"]
    if np.any(times[1:] < times[:-1]):
        # A stable sort keeps the file order of records with the same time.
        records = records[np.argsort(times, kind="stable")]
        records.flags.writeable = False
    return records
