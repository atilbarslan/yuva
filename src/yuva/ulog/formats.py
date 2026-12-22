"""Format messages and their NumPy data types.

Spec sections: "Data types" and "'F': Format Message".
"""

import re
from collections.abc import Iterable, Mapping
from graphlib import CycleError, TopologicalSorter
from typing import Any, NamedTuple

import numpy as np

from yuva.ulog.errors import ULogError

# Spec section "Data types". The "<" means little endian.
BASIC_TYPES: dict[str, np.dtype[Any]] = {
    "int8_t": np.dtype("i1"),
    "uint8_t": np.dtype("u1"),
    "int16_t": np.dtype("<i2"),
    "uint16_t": np.dtype("<u2"),
    "int32_t": np.dtype("<i4"),
    "uint32_t": np.dtype("<u4"),
    "int64_t": np.dtype("<i8"),
    "uint64_t": np.dtype("<u8"),
    "float": np.dtype("<f4"),
    "double": np.dtype("<f8"),
    "bool": np.dtype("?"),
    "char": np.dtype("S1"),
}

# The size of a message is stored in 16 bits, so no logged message can be larger.
MAX_SIZE = 0xFFFF
# The spec sets no limit. This one protects against damaged or hostile files.
MAX_NESTING = 100

MESSAGE_NAME = re.compile(r"[a-zA-Z0-9_\-/]+")
FIELD = re.compile(
    r"(?P<type>[a-zA-Z0-9_\-/]+)(?:\[(?P<length>[0-9]{1,5})\])? (?P<name>[a-zA-Z0-9_]+)"
)


class Field(NamedTuple):
    """One field of a format. The length is None if the field is not an array."""

    type: str
    length: int | None
    name: str

    @property
    def is_padding(self) -> bool:
        """Padding only aligns the data. Its content has no meaning."""
        return self.name.startswith("_padding")


class Format(NamedTuple):
    """The definition of one message."""

    name: str
    fields: tuple[Field, ...]


class Layout(NamedTuple):
    """The binary layout of a format."""

    dtype: np.dtype[Any]
    # The size without padding at the end. A writer may leave this padding out.
    min_size: int
    depth: int


def parse_format(payload: bytes) -> Format:
    """Parse the text "message_name:type field;type[length] field;"."""
    try:
        text = payload.decode("ascii")
    except UnicodeDecodeError as error:
        raise ULogError(f"format is not plain ASCII text: {payload[:80]!r}") from error

    name, colon, body = text.partition(":")
    if not colon or not MESSAGE_NAME.fullmatch(name):
        raise ULogError(f"format has no valid message name: {text[:80]!r}")
    if name in BASIC_TYPES:
        raise ULogError(f"format {name!r} has the name of a basic type")

    fields = []
    for part in body.removesuffix(";").split(";"):
        match = FIELD.fullmatch(part)
        if not match:
            raise ULogError(f"format {name!r} has an invalid field: {part[:80]!r}")
        length = None if match["length"] is None else int(match["length"])
        if length == 0:
            raise ULogError(f"format {name!r} has an array of length 0: {part!r}")
        fields.append(Field(match["type"], length, match["name"]))

    names = [field.name for field in fields if not field.is_padding]
    if len(set(names)) != len(names):
        raise ULogError(f"format {name!r} uses a field name twice")
    return Format(name, tuple(fields))


def build_layouts(
    formats: Mapping[str, Format], wanted: Iterable[str]
) -> dict[str, Layout]:
    """Build the layout of the wanted formats and of every format inside them.

    A format can use another one that is defined later in the file. For this
    reason, call this function after all formats are known.
    """
    needed = {name: formats[name] for name in _with_nested(formats, wanted)}
    layouts: dict[str, Layout] = {}
    for name in _dependency_order(needed):
        layouts[name] = _build_layout(needed[name], layouts)
    return layouts


def check_circles(formats: Mapping[str, Format]) -> None:
    """Raise an error if formats depend on each other in a circle.

    The specification forbids this, even if no topic uses the formats.
    """
    _dependency_order(formats)


def _dependency_order(formats: Mapping[str, Format]) -> list[str]:
    """Sort the formats so that nested ones come first. Refuse circles."""
    graph = {
        name: [field.type for field in fmt.fields if field.type in formats]
        for name, fmt in formats.items()
    }
    try:
        return list(TopologicalSorter(graph).static_order())
    except CycleError as error:
        circle = " -> ".join(reversed(error.args[1]))
        raise ULogError(f"formats depend on each other in a circle: {circle}") from None


def _with_nested(formats: Mapping[str, Format], wanted: Iterable[str]) -> set[str]:
    """Collect the wanted formats and all formats that they use."""
    needed: set[str] = set()
    open_names = list(wanted)
    while open_names:
        name = open_names.pop()
        if name in needed:
            continue
        needed.add(name)
        for field in formats[name].fields:
            if field.type in BASIC_TYPES:
                continue
            if field.type not in formats:
                raise ULogError(f"format {name!r} uses unknown type {field.type!r}")
            open_names.append(field.type)
    return needed


def _build_layout(fmt: Format, layouts: Mapping[str, Layout]) -> Layout:
    names: list[str] = []
    types: list[np.dtype[Any]] = []
    offsets: list[int] = []
    size = min_size = depth = 0

    for field in fmt.fields:
        basic = BASIC_TYPES.get(field.type)
        base = layouts[field.type].dtype if basic is None else basic
        if basic is None:
            depth = max(depth, layouts[field.type].depth + 1)

        # Fields follow each other without gaps. The spec has no hidden alignment.
        offset = size
        size += base.itemsize * (field.length or 1)
        if size > MAX_SIZE:
            raise ULogError(f"format {fmt.name!r} is larger than {MAX_SIZE} bytes")
        if field.is_padding:
            continue

        min_size = size
        names.append(field.name)
        offsets.append(offset)
        types.append(_field_dtype(field, base))

    if depth > MAX_NESTING:
        raise ULogError(f"format {fmt.name!r} has more than {MAX_NESTING} levels")
    # Padding has no name here, so NumPy skips it but keeps the full size.
    dtype = np.dtype(
        {"names": names, "formats": types, "offsets": offsets, "itemsize": size}
    )
    return Layout(dtype, min_size, depth)


def _field_dtype(field: Field, base: np.dtype[Any]) -> np.dtype[Any]:
    if field.length is None:
        return base
    if field.type == "char":
        # A char array is a string.
        return np.dtype(f"S{field.length}")
    return np.dtype((base, (field.length,)))
