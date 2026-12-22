"""The content of a ULog file as Python objects."""

from dataclasses import dataclass
from typing import NamedTuple

import numpy as np
from numpy.typing import NDArray

Records = NDArray[np.void]
Scalar = int | float | str
# A char array is a string. Other arrays are lists.
Value = Scalar | list[Scalar]


class TopicKey(NamedTuple):
    """The name of a message and the number of its instance."""

    name: str
    multi_id: int = 0


class ParameterChange(NamedTuple):
    """A parameter that was set after the start of logging.

    ULog stores no time for a parameter change, so the time here is approximate.
    The two limits come from the messages around the change in the file. Data
    messages and text messages have a time. The writer can store messages later
    than they happened, so the real time can be outside of these limits. For the
    same reason, not_before can be larger than not_after.
    """

    name: str
    value: Scalar
    not_before: int | None = None
    """Time of the last message with a time before the change, in microseconds."""
    not_after: int | None = None
    """Time of the first message with a time after the change, in microseconds."""


class LogText(NamedTuple):
    """A text message from the autopilot."""

    timestamp: int
    """Time in microseconds."""
    level: int
    """0 is the most serious level and 7 is the least serious one."""
    text: str
    tag: int | None = None
    """The source of the message. Only tagged messages have it."""


@dataclass(frozen=True)
class ULog:
    """The content of a ULog file."""

    version: int
    start_timestamp: int
    """Start of logging in microseconds."""
    appended_offsets: tuple[int, ...]
    """Places in the file where data was appended later, for example after a crash."""
    topics: dict[TopicKey, Records]
    """One structured array for each topic, with one record per logged message.

    The records are sorted by time. Nested formats are nested records. The arrays
    are read only. A bool is always stored as 0 or 1.
    """
    info: dict[str, Value]
    multi_info: dict[str, list[Value]]
    """Information with several entries per name. Split entries are joined."""
    parameters: dict[str, Scalar]
    """Parameters at the start of logging."""
    changed_parameters: list[ParameterChange]
    system_defaults: dict[str, Scalar]
    """Default values of parameters for the whole system."""
    configuration_defaults: dict[str, Scalar]
    """Default values of parameters for this configuration, such as the airframe."""
    texts: list[LogText]
    dropouts: list[int]
    """Duration of each dropout in milliseconds. Data was lost during a dropout."""
    warnings: list[str]
    """Problems in the file. The reader skipped or changed something."""
