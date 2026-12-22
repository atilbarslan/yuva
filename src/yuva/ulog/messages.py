"""Parse the content of single messages.

Each function gets the bytes after the message header. It raises ULogError if the
content breaks the specification. Format messages are in formats.py.
"""

import re
import struct
from collections.abc import Sequence
from typing import NamedTuple

import numpy as np

from yuva.ulog.errors import ULogError
from yuva.ulog.formats import BASIC_TYPES
from yuva.ulog.log import LogText, Scalar, Value

SUBSCRIPTION = struct.Struct("<BH")
TEXT = struct.Struct("<BQ")
TAGGED_TEXT = struct.Struct("<BHQ")
UINT16 = struct.Struct("<H")
SYNC_MAGIC = bytes([0x2F, 0x73, 0x13, 0x20, 0x25, 0x0C, 0xBB, 0x12])

KEY = re.compile(
    r"(?P<type>[a-z0-9_]+)(?:\[(?P<length>[0-9]{1,5})\])? (?P<name>[a-zA-Z0-9_\-/]+)"
)


class Subscription(NamedTuple):
    """Connects a topic to the msg_id of its data messages."""

    multi_id: int
    msg_id: int
    name: str


class KeyValue(NamedTuple):
    """A named value. The raw bytes stay, because a value can be split."""

    name: str
    type: str
    is_array: bool
    raw: bytes


class MultiInfo(NamedTuple):
    """One entry or a part of one entry."""

    is_continued: bool
    item: KeyValue


class DefaultParameter(NamedTuple):
    """A default value and the groups that it belongs to."""

    is_system: bool
    is_configuration: bool
    item: KeyValue


def decode_values(items: Sequence[KeyValue]) -> Value:
    """Return the value of one item or the joined value of a split one."""
    raw = b"".join(item.raw for item in items)
    first = items[0]
    if first.type == "char":
        return raw.decode("utf-8", errors="replace")
    values: list[Scalar] = np.frombuffer(raw, BASIC_TYPES[first.type]).tolist()
    return values if first.is_array or len(items) > 1 else values[0]


def decode_scalar(item: KeyValue) -> Scalar:
    """Return the value of an item that is not an array."""
    value = decode_values([item])
    assert not isinstance(value, list)
    return value


def parse_subscription(payload: bytes) -> Subscription:
    """Spec section "'A': Subscription Message"."""
    if len(payload) <= SUBSCRIPTION.size:
        raise ULogError("subscription is too short")
    multi_id, msg_id = SUBSCRIPTION.unpack_from(payload)
    name = payload[SUBSCRIPTION.size :]
    if not name.isascii():
        raise ULogError(f"subscription name is not ASCII text: {name[:80]!r}")
    return Subscription(multi_id, msg_id, name.decode("ascii"))


def parse_unsubscription(payload: bytes) -> int:
    """Spec section "'R': Unsubscription Message". Return the msg_id."""
    return _parse_uint16(payload, "unsubscription")


def parse_dropout(payload: bytes) -> int:
    """Spec section "'O': Dropout Message". Return the duration in ms."""
    return _parse_uint16(payload, "dropout")


def parse_sync(payload: bytes) -> None:
    """Spec section "'S': Synchronization message"."""
    if payload != SYNC_MAGIC:
        raise ULogError("synchronization message has wrong content")


def parse_info(payload: bytes) -> KeyValue:
    """Spec section "'I': Information Message"."""
    if not payload:
        raise ULogError("message with a key is empty")
    end = 1 + payload[0]
    key = payload[1:end]
    match = KEY.fullmatch(key.decode("ascii", errors="replace"))
    if len(key) != payload[0] or not match or match["type"] not in BASIC_TYPES:
        raise ULogError(f"key is not valid: {key[:80]!r}")

    length = 1 if match["length"] is None else int(match["length"])
    # PX4 writes char[0] for an empty text. Other empty arrays have no known use.
    if length == 0 and match["type"] != "char":
        raise ULogError(f"{match['name']!r} is an array of length 0")
    needed = BASIC_TYPES[match["type"]].itemsize * length
    raw = payload[end:]
    if len(raw) != needed:
        raise ULogError(
            f"value of {match['name']!r} has {len(raw)} bytes, but it needs {needed}"
        )
    return KeyValue(match["name"], match["type"], match["length"] is not None, raw)


def parse_multi_info(payload: bytes) -> MultiInfo:
    """Spec section "'M': Multi Information Message"."""
    if not payload or payload[0] > 1:
        raise ULogError("multi information has a wrong is_continued value")
    return MultiInfo(payload[0] == 1, parse_info(payload[1:]))


def parse_parameter(payload: bytes) -> KeyValue:
    """Spec section "'P': Parameter Message"."""
    item = parse_info(payload)
    if item.is_array or item.type not in ("int32_t", "float"):
        raise ULogError(f"parameter {item.name!r} is not an int32_t or a float")
    return item


def parse_default_parameter(payload: bytes) -> DefaultParameter:
    """Spec section "'Q': Default Parameter Message"."""
    if not payload or not payload[0] & 0b11:
        raise ULogError("default parameter belongs to no known group")
    item = parse_parameter(payload[1:])
    return DefaultParameter(bool(payload[0] & 1), bool(payload[0] & 2), item)


def parse_text(payload: bytes) -> LogText:
    """Spec section "'L': Logged String Message"."""
    if len(payload) < TEXT.size:
        raise ULogError("text message is too short")
    level, timestamp = TEXT.unpack_from(payload)
    return LogText(timestamp, _parse_level(level), _decode(payload[TEXT.size :]))


def parse_tagged_text(payload: bytes) -> LogText:
    """Spec section "'C': Tagged Logged String Message"."""
    if len(payload) < TAGGED_TEXT.size:
        raise ULogError("tagged text message is too short")
    level, tag, timestamp = TAGGED_TEXT.unpack_from(payload)
    text = _decode(payload[TAGGED_TEXT.size :])
    return LogText(timestamp, _parse_level(level), text, tag)


def _parse_uint16(payload: bytes, name: str) -> int:
    if len(payload) != UINT16.size:
        raise ULogError(f"{name} message has {len(payload)} bytes, but it needs 2")
    value: int = UINT16.unpack(payload)[0]
    return value


def _parse_level(level: int) -> int:
    """The level is a character from '0' to '7'."""
    if not ord("0") <= level <= ord("7"):
        raise ULogError(f"text message has unknown level {level}")
    return level - ord("0")


def _decode(text: bytes) -> str:
    return text.decode("utf-8", errors="replace")
