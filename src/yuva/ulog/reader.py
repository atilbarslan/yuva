"""Read a ULog file.

The reader does not trust the file. It checks each message before it uses it. A
wrong message is skipped with a warning. If the reader loses its place in the
file, it searches for the next synchronization message.
"""

import re
import struct
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from itertools import pairwise
from os import PathLike
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np
from numpy.typing import NDArray

from yuva.ulog.errors import ULogError
from yuva.ulog.formats import (
    Format,
    Layout,
    build_layouts,
    check_circles,
    parse_format,
)
from yuva.ulog.log import (
    LogText,
    ParameterChange,
    Records,
    Scalar,
    TopicKey,
    ULog,
    Value,
)
from yuva.ulog.messages import (
    SYNC_MAGIC,
    DefaultParameter,
    KeyValue,
    MultiInfo,
    decode_scalar,
    decode_values,
    parse_default_parameter,
    parse_dropout,
    parse_info,
    parse_multi_info,
    parse_parameter,
    parse_subscription,
    parse_sync,
    parse_tagged_text,
    parse_text,
    parse_unsubscription,
)

# Spec section "Header Section": file magic, version and start time.
MAGIC = b"ULog\x01\x12\x35"
HEADER = struct.Struct("<7sBQ")
# The spec gives 1 as the current value here, but its version history goes up to 2.
# It does not describe 0. Two of the logs in docs/crosscheck_logs.txt have it.
KNOWN_VERSIONS = (0, 1, 2)
# Spec section "Definition & Data Section Message Header": size and type.
MESSAGE_HEADER = struct.Struct("<HB")
# Spec section "'B': Flag Bits Message".
FLAG_BITS = struct.Struct("<8s8s3Q")
DATA_APPENDED = 0x01
# A complete synchronization message with its header.
SYNC_MESSAGE = MESSAGE_HEADER.pack(len(SYNC_MAGIC), ord("S")) + SYNC_MAGIC

# A message without a type and without content. Damaged files can have long blocks of
# zero bytes, which look like many of these messages.
ZEROS = re.compile(rb"(?:\0\0\0)+")

DATA = ord("D")
MSG_ID_SIZE = 2
TIMESTAMP = struct.Struct("<Q")

PARSERS: dict[int, Callable[[bytes], object]] = {
    ord("F"): parse_format,
    ord("I"): parse_info,
    ord("M"): parse_multi_info,
    ord("P"): parse_parameter,
    ord("Q"): parse_default_parameter,
    ord("L"): parse_text,
    ord("C"): parse_tagged_text,
    ord("S"): parse_sync,
    ord("O"): parse_dropout,
    ord("R"): parse_unsubscription,
}


def read_ulog(path: str | PathLike[str]) -> ULog:
    """Read a ULog file. The whole file is loaded into memory."""
    return parse_ulog(Path(path).read_bytes())


def parse_ulog(data: bytes) -> ULog:
    """Read the content of a ULog file from memory."""
    return _Reader(data).read()


@dataclass
class _Topic:
    """The layout of a topic and its logged bytes."""

    key: TopicKey
    layout: Layout
    # The limits for the size of a data message, with the msg_id.
    min_size: int
    max_size: int
    # The place of the timestamp in a data message, with the msg_id.
    timestamp_offset: int
    chunks: list[bytes] = field(default_factory=list)


class _NewTopic(NamedTuple):
    msg_id: int
    key: TopicKey
    layout: Layout
    timestamp_offset: int


class _Warnings:
    """Collects warnings. Equal ones are counted and not repeated."""

    def __init__(self) -> None:
        self._found: dict[str, tuple[int, int | None]] = {}

    def add(self, text: str, position: int | None = None) -> None:
        count, first = self._found.get(text, (0, position))
        self._found[text] = (count + 1, first)

    def lines(self) -> list[str]:
        lines = []
        for text, (count, first) in self._found.items():
            place = "" if first is None else f"at byte {first}"
            if count > 1:
                place = f"{count} times, first {place}" if place else f"{count} times"
            lines.append(f"{text} ({place})" if place else text)
        return lines


class _Reader:
    """Goes through the file once and collects its content."""

    def __init__(self, data: bytes) -> None:
        self.data = data
        self.warnings = _Warnings()
        self.formats: dict[str, Format] = {}
        self.topics: dict[TopicKey, _Topic] = {}
        self.names_by_id: dict[int, TopicKey] = {}
        # Only topics with an active subscription are in this table.
        self.topics_by_id: dict[int, _Topic] = {}
        self.info: dict[str, Value] = {}
        self.multi_info: dict[str, list[list[KeyValue]]] = {}
        self.parameters: dict[str, Scalar] = {}
        self.changed_parameters: list[ParameterChange] = []
        # Changes that still wait for the next message with a time.
        self.waiting_changes: list[int] = []
        # The last message with a time. For data it is read only when needed.
        self.last_data: tuple[_Topic, int] | None = None
        self.last_text: tuple[int, int] | None = None
        self.system_defaults: dict[str, Scalar] = {}
        self.configuration_defaults: dict[str, Scalar] = {}
        self.texts: list[LogText] = []
        self.dropouts: list[int] = []
        # Spec section "Definitions Section": it ends before the first subscription
        # or text message. A tagged text is a text message too.
        self.in_definitions = True
        # All messages before this place were already checked by _leads_to_message.
        self.trusted_until = 0

    def read(self) -> ULog:
        version, start_timestamp = self._read_header()
        start, offsets = self._read_flag_bits()

        # The log can stop in the middle of a message before appended data. For
        # this reason, each part is read on its own.
        size = len(self.data)
        for begin, end in pairwise((start, *offsets, size)):
            if begin > size:
                self.warnings.add("file ends before its appended data")
            self._read_part(begin, min(end, size))

        check_circles(self.formats)
        return ULog(
            version=version,
            start_timestamp=start_timestamp,
            appended_offsets=offsets,
            topics={key: self._records(topic) for key, topic in self.topics.items()},
            info=self.info,
            multi_info={
                name: [decode_values(parts) for parts in entries]
                for name, entries in self.multi_info.items()
            },
            parameters=self.parameters,
            changed_parameters=self.changed_parameters,
            system_defaults=self.system_defaults,
            configuration_defaults=self.configuration_defaults,
            texts=self.texts,
            dropouts=self.dropouts,
            warnings=self.warnings.lines(),
        )

    def _read_header(self) -> tuple[int, int]:
        """Read the version and the start time."""
        if not self.data.startswith(MAGIC):
            raise ULogError("not a ULog file: the first 7 bytes are wrong")
        if len(self.data) < HEADER.size:
            raise ULogError(
                f"file ends inside the header: it has only {len(self.data)} bytes"
            )
        _, version, start_timestamp = HEADER.unpack_from(self.data)
        if version not in KNOWN_VERSIONS:
            self.warnings.add(f"file has unknown format version {version}")
        return version, start_timestamp

    def _read_flag_bits(self) -> tuple[int, tuple[int, ...]]:
        """Read the flag bits if the file has them.

        Return the place of the next message and the offsets of appended data.
        Files of version 1 can have no flag bits.
        """
        start = HEADER.size
        begin = start + MESSAGE_HEADER.size
        if len(self.data) < begin:
            return start, ()
        size, kind = MESSAGE_HEADER.unpack_from(self.data, start)
        end = begin + size
        if kind != ord("B") or end > len(self.data):
            return start, ()
        if size < FLAG_BITS.size:
            raise ULogError(
                f"flag bits message has {size} bytes, but it needs {FLAG_BITS.size}"
            )

        # Unknown compat flags are safe to ignore. So are extra bytes at the end.
        _, incompat_flags, *offsets = FLAG_BITS.unpack_from(self.data, begin)
        unknown = [
            f"incompat_flags[{index}] bit {bit}"
            for index, value in enumerate(incompat_flags)
            for bit in range(8)
            if value >> bit & 1 and (index, 1 << bit) != (0, DATA_APPENDED)
        ]
        if unknown:
            raise ULogError(
                "log uses features that this reader does not know: "
                + ", ".join(unknown)
            )

        if not incompat_flags[0] & DATA_APPENDED:
            return end, ()
        used = tuple(offset for offset in offsets if offset)
        if not used:
            raise ULogError("log should have appended data, but all offsets are zero")
        # A writer must fill the first offset that is zero.
        if 0 in offsets[: len(used)]:
            self.warnings.add(
                f"offsets of appended data have a zero before a used one: {offsets}"
            )
        if any(later <= earlier for earlier, later in pairwise((end - 1, *used))):
            raise ULogError(f"offsets of appended data are not valid: {used}")
        return end, used

    def _read_part(self, position: int, part_end: int) -> None:
        """Read all messages between two places in the file."""
        data = self.data
        unpack = MESSAGE_HEADER.unpack_from
        header_size = MESSAGE_HEADER.size
        topics_by_id = self.topics_by_id
        waiting_changes = self.waiting_changes
        last_topic: _Topic | None = None
        last_begin = 0

        while position + header_size <= part_end:
            size, kind = unpack(data, position)
            begin = position + header_size
            end = begin + size

            # Most messages are data messages, so they have a short way.
            if kind == DATA and size >= MSG_ID_SIZE and end <= part_end:
                topic = topics_by_id.get(data[begin] | data[begin + 1] << 8)
                if topic and topic.min_size <= size <= topic.max_size:
                    topic.chunks.append(data[begin + MSG_ID_SIZE : end])
                    last_topic = topic
                    last_begin = begin
                    if waiting_changes:
                        self._close_changes(self._data_time(topic, begin))
                    position = end
                    continue

            if last_topic:
                self.last_data = (last_topic, last_begin)
            position = self._read_other(kind, position, end, part_end)

        if last_topic:
            self.last_data = (last_topic, last_begin)
        if position < part_end:
            self._drop_end(position, part_end)

    def _read_other(self, kind: int, start: int, end: int, part_end: int) -> int:
        """Read one message that is not plain data. Return the next position."""
        if end > part_end:
            return self._find_sync(start, part_end)
        zeros = ZEROS.match(self.data, start, part_end)
        if zeros and self._leads_to_message(zeros.end(), part_end):
            size = zeros.end() - start
            self.warnings.add(f"block of {size} zero bytes was skipped", start)
            return zeros.end()

        # A wrong size can hide good messages inside this one. A synchronization
        # message that starts in here shows this.
        limit = min(end + len(SYNC_MESSAGE) - 1, part_end)
        sync = self.data.find(SYNC_MESSAGE, start + 1, limit)
        if sync >= 0:
            return self._skip_to(sync, start)
        try:
            content = self._parse(kind, start + MESSAGE_HEADER.size, end)
        except ULogError as error:
            if not self._leads_to_message(end, part_end):
                return self._find_sync(start, part_end)
            self.warnings.add(f"message was skipped: {error}", start)
            return end

        self._store(kind, content, start)
        return end

    def _find_sync(self, start: int, part_end: int) -> int:
        """Search for the next synchronization message after a damaged place."""
        sync = self.data.find(SYNC_MESSAGE, start + 1, part_end)
        if sync >= 0:
            return self._skip_to(sync, start)
        size, _ = MESSAGE_HEADER.unpack_from(self.data, start)
        if start + MESSAGE_HEADER.size + size > part_end:
            self._drop_end(start, part_end)
        else:
            self.warnings.add(
                f"file is damaged and has no later synchronization message: "
                f"{part_end - start} bytes were skipped",
                start,
            )
        return part_end

    def _drop_end(self, start: int, part_end: int) -> None:
        self.warnings.add(
            f"unfinished message at the end was dropped: {part_end - start} bytes",
            start,
        )

    def _skip_to(self, sync: int, start: int) -> int:
        self.warnings.add(f"file is damaged: {sync - start} bytes were skipped", start)
        return sync

    def _leads_to_message(self, position: int, part_end: int) -> bool:
        """Check if a good message or the end of the part follows.

        The reader uses this to decide if it is still at the right place. Several
        unknown messages can follow each other, so it looks behind them.
        """
        start = position
        while position > self.trusted_until and position != part_end:
            zeros = ZEROS.match(self.data, position, part_end)
            if zeros:
                position = zeros.end()
                continue
            begin = position + MESSAGE_HEADER.size
            if begin > part_end:
                return False
            size, kind = MESSAGE_HEADER.unpack_from(self.data, position)
            if begin + size > part_end:
                return False
            try:
                self._parse(kind, begin, begin + size)
            except ULogError:
                position = begin + size
            else:
                break
        if position > start:
            self.trusted_until = max(self.trusted_until, position)
        return True

    def _parse(self, kind: int, begin: int, end: int) -> object:
        """Parse one message without a change to the collected content."""
        if kind == DATA:
            self._check_data(begin, end)
            return None
        payload = self.data[begin:end]
        if kind == ord("A"):
            return self._parse_new_topic(payload)
        if kind == ord("B"):
            raise ULogError("flag bits are not the first message")
        parser = PARSERS.get(kind)
        if parser is None:
            raise ULogError(f"unknown message type {chr(kind)!r}")
        return parser(payload)

    def _check_data(self, begin: int, end: int) -> None:
        """Raise an error if a data message fits no topic."""
        size = end - begin
        if size < MSG_ID_SIZE:
            raise ULogError("data message is too short")
        msg_id = self.data[begin] | self.data[begin + 1] << 8
        topic = self.topics_by_id.get(msg_id)
        if topic is None:
            raise ULogError(f"data for msg_id {msg_id} has no active subscription")
        if not topic.min_size <= size <= topic.max_size:
            raise ULogError(
                f"data of topic {topic.key.name!r} has {size - MSG_ID_SIZE} bytes, "
                f"but its format needs {topic.layout.min_size} to "
                f"{topic.layout.dtype.itemsize}"
            )

    def _parse_new_topic(self, payload: bytes) -> _NewTopic:
        multi_id, msg_id, name = parse_subscription(payload)
        key = TopicKey(name, multi_id)
        if self.names_by_id.get(msg_id, key) != key:
            raise ULogError(f"msg_id {msg_id} is used by two subscriptions")
        if name not in self.formats:
            raise ULogError(f"subscription to {name!r} has no format")
        known = self.topics.get(key)
        if known:
            return _NewTopic(msg_id, key, known.layout, known.timestamp_offset)

        layout = build_layouts(self.formats, [name])[name]
        fields = layout.dtype.fields
        if not fields or "timestamp" not in fields:
            raise ULogError(f"topic {name!r} has no timestamp field")
        if fields["timestamp"][0] != np.dtype("<u8"):
            raise ULogError(f"timestamp of topic {name!r} is not a uint64_t")
        offset = fields["timestamp"][1] + MSG_ID_SIZE
        return _NewTopic(msg_id, key, layout, offset)

    def _store(self, kind: int, content: object, start: int) -> None:
        """Add the content of a good message to the log."""
        if kind in (ord("A"), ord("L"), ord("C")):
            self.in_definitions = False

        match content:
            case Format(name=name):
                # Spec section "Data Section": its list has no format message.
                if not self.in_definitions:
                    self.warnings.add(
                        f"format {name!r} is defined after the definitions section",
                        start,
                    )
                if self.formats.setdefault(name, content) != content:
                    self.warnings.add(
                        f"second definition of format {name!r} was ignored", start
                    )
            case _NewTopic(msg_id=msg_id, key=key, layout=layout):
                topic = self.topics.get(key)
                if topic is None:
                    topic = self.topics[key] = _Topic(
                        key,
                        layout,
                        layout.min_size + MSG_ID_SIZE,
                        layout.dtype.itemsize + MSG_ID_SIZE,
                        content.timestamp_offset,
                    )
                self.names_by_id[msg_id] = key
                self.topics_by_id[msg_id] = topic
            case KeyValue(name=name) if kind == ord("I"):
                self._set(self.info, name, decode_values([content]), "info", start)
            case KeyValue(name=name):
                value = decode_scalar(content)
                if self.in_definitions:
                    self._set(self.parameters, name, value, "parameter", start)
                else:
                    self.waiting_changes.append(len(self.changed_parameters))
                    self.changed_parameters.append(
                        ParameterChange(name, value, not_before=self._last_time())
                    )
            case MultiInfo(is_continued=is_continued, item=item):
                self._store_multi_info(is_continued, item, start)
            case DefaultParameter(item=item):
                value = decode_scalar(item)
                if content.is_system:
                    self.system_defaults[item.name] = value
                if content.is_configuration:
                    self.configuration_defaults[item.name] = value
            case LogText(timestamp=timestamp):
                self.texts.append(content)
                self.last_text = (timestamp, start)
                self._close_changes(timestamp)
            case int() if kind == ord("O"):
                self.dropouts.append(content)
            case int():
                if self.topics_by_id.pop(content, None) is None:
                    self.warnings.add(
                        f"unsubscription of msg_id {content} has no subscription", start
                    )

    def _data_time(self, topic: _Topic, begin: int) -> int:
        """Read the timestamp of one data message."""
        time: int = TIMESTAMP.unpack_from(self.data, begin + topic.timestamp_offset)[0]
        return time

    def _last_time(self) -> int | None:
        """Return the time of the last message that has one."""
        if self.last_text and (
            not self.last_data or self.last_text[1] > self.last_data[1]
        ):
            return self.last_text[0]
        return self._data_time(*self.last_data) if self.last_data else None

    def _close_changes(self, time: int) -> None:
        """Give the waiting parameter changes the time of the next message."""
        for index in self.waiting_changes:
            change = self.changed_parameters[index]
            self.changed_parameters[index] = change._replace(not_after=time)
        self.waiting_changes.clear()

    def _set[T](
        self, target: dict[str, T], name: str, value: T, label: str, start: int
    ) -> None:
        """Store a value. A name should be there only once."""
        # The text form is equal for two NaN values.
        if name in target and repr(target[name]) != repr(value):
            self.warnings.add(
                f"{label} {name!r} has two values, the last one is used", start
            )
        target[name] = value

    def _store_multi_info(self, is_continued: bool, item: KeyValue, start: int) -> None:
        entries = self.multi_info.setdefault(item.name, [])
        if is_continued and entries and entries[-1][0].type == item.type:
            entries[-1].append(item)
            return
        if is_continued:
            self.warnings.add(
                f"multi information {item.name!r} continues an entry that is missing",
                start,
            )
        entries.append([item])

    def _records(self, topic: _Topic) -> Records:
        """Turn the logged bytes of one topic into a sorted array."""
        dtype = topic.layout.dtype
        chunks: Iterable[bytes] = topic.chunks
        if set(map(len, topic.chunks)) - {dtype.itemsize}:
            # The writer left out the padding at the end.
            chunks = [chunk.ljust(dtype.itemsize, b"\0") for chunk in topic.chunks]

        records: Records = np.frombuffer(b"".join(chunks), dtype=dtype)
        times = records["timestamp"]
        if np.any(times[1:] < times[:-1]):
            name, multi_id = topic.key
            self.warnings.add(
                f"records of topic {name!r} ({multi_id}) were not in time order, "
                "so they were sorted"
            )
            # A stable sort keeps the file order of records with the same time.
            records = records[np.argsort(times, kind="stable")]
        records = self._clean_bools(topic.key, records)
        records.flags.writeable = False
        return records

    def _clean_bools(self, key: TopicKey, records: Records) -> Records:
        """Set every true bool to 1. Some logs hold other bytes in bool fields."""
        topic = key.name if key.multi_id == 0 else f"{key.name} ({key.multi_id})"
        wrong = []
        for path in _bool_fields(records.dtype):
            count = int(np.count_nonzero(_raw_bools(records, path) > 1))
            if count:
                wrong.append(path)
                values, verb = (
                    ("value", "it was") if count == 1 else ("values", "they were")
                )
                self.warnings.add(
                    f"bool field {topic}.{'.'.join(path)} held {count} {values} "
                    f"other than 0 and 1; {verb} set to 1"
                )
        # A sorted array is already a copy. An array over the file bytes is not.
        if wrong and not records.flags.owndata:
            records = records.copy()
        for path in wrong:
            raw = _raw_bools(records, path)
            np.minimum(raw, 1, out=raw)
        return records


def _bool_fields(dtype: np.dtype[Any]) -> Iterator[tuple[str, ...]]:
    """Yield the path of each bool field. Nested formats have longer paths."""
    for name in dtype.names or ():
        # The base of an array field is the type of one element.
        base = dtype[name].base
        if base.kind == "b":
            yield (name,)
        for path in _bool_fields(base):
            yield (name, *path)


def _raw_bools(records: Records, path: tuple[str, ...]) -> NDArray[np.uint8]:
    """Return the bytes of a bool field. This is a view and not a copy."""
    column: NDArray[Any] = records
    for name in path:
        column = column[name]
    return column.view(np.uint8)
