"""Compare our ULog reader with pyulog on real logs.

pyulog is the ULog reader of the PX4 project. The script reads each log with both
readers and compares every value. Run scripts/download_logs.py first.

The two readers show some content in a different form. The function compare turns
the form of pyulog into ours and counts how often this was needed. Then it
compares the values. A value that is different is always reported.
"""

import argparse
import platform
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from numpy.typing import NDArray
from pyulog import ULog as PyULog

from yuva.info import px4_version
from yuva.ulog import ULog, read_ulog

ROOT = Path(__file__).resolve().parents[1]
DATA_FOLDER = ROOT / "data"
# The time of the first run also depends on the disk, so each log is read again.
ROUNDS = 3

FORMS = {
    "char": "char array: numbers in pyulog, byte string here",
    "bool": "bool: number in pyulog, bool here",
    "bool byte": "non-canonical bool byte: raw byte in pyulog, set to 1 here",
    "padding": "padding fields: shown in pyulog, hidden here",
    "empty": "topic without data: missing in pyulog, empty array here",
    "order": "records out of time order: file order in pyulog, sorted here",
    "split topic": "topic with a second msg_id: two topics in pyulog, one here",
    "array": "information array: raw bytes in pyulog, list here",
    "text": "bytes that are not UTF-8: left out in pyulog, marked here",
    "multi info": "split information: list of parts in pyulog, joined here",
    "level": "text level: ASCII code in pyulog, 0 to 7 here",
    "change time": "parameter change: one time in pyulog, two limits here",
}

Column = NDArray[Any]


@dataclass
class Comparison:
    """The result for one log."""

    fields: int = 0
    """Topic fields that both readers should have. Each array element is one."""
    values: int = 0
    """Single values in these fields."""
    other_items: int = 0
    """Information, parameters, texts and dropouts."""
    differences: list[str] = field(default_factory=list)
    different_fields: int = 0
    forms: Counter[str] = field(default_factory=Counter)
    changes: int = 0
    changes_inside: int = 0
    """Parameter changes where the time of pyulog is inside of our limits."""
    changes_at_start: int = 0
    """Parameter changes where the time of pyulog is equal to not_before."""
    changes_reversed: int = 0
    """Parameter changes where not_before is larger than not_after."""

    def expect_equal(self, name: str, ours: object, theirs: object) -> None:
        """Compare one item that is not topic data."""
        self.other_items += 1
        # The text form also compares the type. It is equal for two NaN values.
        if repr(ours) != repr(theirs):
            self.differences.append(
                f"{name}: {str(ours)[:60]!r} here, {str(theirs)[:60]!r} in pyulog"
            )


def compare(ours: ULog, theirs: PyULog) -> Comparison:
    """Compare the content of one log."""
    result = Comparison()
    result.expect_equal("start time", ours.start_timestamp, theirs.start_timestamp)
    _compare_topics(ours, theirs, result)
    _compare_info(ours, theirs, result)
    _compare_parameters(ours, theirs, result)
    _compare_texts(ours, theirs, result)
    result.expect_equal(
        "dropouts", ours.dropouts, [drop.duration for drop in theirs.dropouts]
    )
    return result


def flatten(records: Column, prefix: str = "") -> Iterator[tuple[str, Column, str]]:
    """Yield each field with the name that pyulog uses and the needed form."""
    for name in records.dtype.names or ():
        yield from _flatten_field(records[name], prefix + name)


def _flatten_field(column: Column, name: str) -> Iterator[tuple[str, Column, str]]:
    if column.ndim > 1:
        for index in range(column.shape[1]):
            yield from _flatten_field(column[:, index], f"{name}[{index}]")
    elif column.dtype.names is not None:
        yield from flatten(column, f"{name}.")
    elif column.dtype.kind == "S":
        size = column.dtype.itemsize
        raw = np.ascontiguousarray(column).view("i1").reshape(len(column), size)
        for index in range(size):
            # One char and an array with one char look the same in NumPy.
            yield f"{name}[{index}]" if size > 1 else name, raw[:, index], "char"
    elif column.dtype.kind == "b":
        yield name, np.ascontiguousarray(column).view("i1"), "bool"
    else:
        yield name, column, ""


def _compare_topics(ours: ULog, theirs: PyULog, result: Comparison) -> None:
    datasets: dict[tuple[str, int], list[Any]] = {}
    for dataset in theirs.data_list:
        datasets.setdefault((dataset.name, dataset.multi_id), []).append(dataset)

    for key in datasets.keys() - ours.topics.keys():
        result.differences.append(f"topic {key} is missing here")
    for key, records in ours.topics.items():
        name = f"{key.name} {key.multi_id}"
        parts = datasets.get(key, [])
        if not parts:
            if len(records):
                result.differences.append(f"topic {name} is missing in pyulog")
            else:
                result.forms["empty"] += 1
            continue
        if len(parts) > 1:
            result.forms["split topic"] += 1
            parts = sorted(parts, key=lambda part: int(part.msg_id))

        columns: dict[str, Column] = {
            column: np.concatenate([part.data[column] for part in parts])
            for column in parts[0].data
        }
        times = columns["timestamp"]
        if np.any(times[1:] < times[:-1]):
            result.forms["order"] += 1
            order = np.argsort(times, kind="stable")
            columns = {column: values[order] for column, values in columns.items()}
        _compare_columns(name, records, columns, result)


def _compare_columns(
    topic: str, records: Column, columns: dict[str, Column], result: Comparison
) -> None:
    for name, ours, form in flatten(records):
        result.fields += 1
        result.values += len(ours)
        theirs = columns.pop(name, None)
        if theirs is None and form == "char":
            theirs = columns.pop(f"{name}[0]", None)
        if form:
            result.forms[form] += 1
        if form == "bool" and theirs is not None:
            # A byte other than 0 and 1 is still true. Our reader sets it to 1.
            wrong = np.count_nonzero(theirs.view("u1") > 1)
            if wrong:
                result.forms["bool byte"] += int(wrong)
                theirs = (theirs != 0).astype(theirs.dtype)
        problem = _difference(ours, theirs)
        if problem:
            result.different_fields += 1
            result.differences.append(f"{topic} {name}: {problem}")
    for name in columns:
        if any(part.startswith("_padding") for part in name.split(".")):
            result.forms["padding"] += 1
        else:
            result.different_fields += 1
            result.differences.append(f"{topic} {name} is missing here")


def _difference(ours: Column, theirs: Column | None) -> str | None:
    if theirs is None:
        return "missing in pyulog"
    if ours.dtype != theirs.dtype:
        return f"type {ours.dtype} here, {theirs.dtype} in pyulog"
    if len(ours) != len(theirs):
        return f"{len(ours)} records here, {len(theirs)} in pyulog"
    # The bytes are equal only if every bit is equal. This also works for NaN.
    if ours.tobytes() != theirs.tobytes():
        size = ours.dtype.itemsize
        raw = [
            np.ascontiguousarray(c).view("u1").reshape(-1, size) for c in (ours, theirs)
        ]
        rows = np.flatnonzero((raw[0] != raw[1]).any(axis=1))
        first = rows[0]
        return (
            f"{len(rows)} values are different, first at record {first}: "
            f"{ours[first]} here, {theirs[first]} in pyulog"
        )
    return None


def _same_form(ours: object, theirs: object, result: Comparison) -> object:
    """Turn an information value of pyulog into our form."""
    if isinstance(ours, list) and isinstance(theirs, bytes):
        result.forms["array"] += 1
        if ours and isinstance(ours[0], float):
            kinds = ["<f4", "<f8"]
        else:
            kinds = ["u1", "i1", "<u2", "<i2", "<u4", "<i4", "<u8", "<i8", "?"]
        for kind in kinds:
            if len(theirs) == len(ours) * np.dtype(kind).itemsize:
                values = np.frombuffer(theirs, kind).tolist()
                if repr(values) == repr(ours):
                    return values
    if isinstance(ours, str) and isinstance(theirs, str) and ours != theirs:
        # Our reader puts U+FFFD where the bytes are not UTF-8.
        if "\ufffd" in ours and ours.replace("\ufffd", "") == theirs.replace(
            "\ufffd", ""
        ):
            result.forms["text"] += 1
            return ours
    return theirs


def _compare_dicts(
    label: str, ours: dict[str, Any], theirs: dict[str, Any], result: Comparison
) -> None:
    for name in sorted(ours.keys() | theirs.keys()):
        value = ours.get(name)
        other = _same_form(value, theirs.get(name), result)
        result.expect_equal(f"{label} {name}", value, other)


def _compare_info(ours: ULog, theirs: PyULog, result: Comparison) -> None:
    _compare_dicts("information", ours.info, theirs.msg_info_dict, result)
    joined: dict[str, Any] = {}
    for name, entries in theirs.msg_info_multiple_dict.items():
        result.forms["multi info"] += sum(len(parts) > 1 for parts in entries)
        joined[name] = [
            b"".join(parts) if isinstance(parts[0], bytes) else "".join(parts)
            for parts in entries
        ]
    for name in sorted(ours.multi_info.keys() | joined.keys()):
        values = ours.multi_info.get(name, [])
        others = joined.get(name, [])
        result.expect_equal(f"entries of {name}", len(values), len(others))
        for index, (value, other) in enumerate(zip(values, others, strict=False)):
            other = _same_form(value, other, result)
            result.expect_equal(f"multi information {name} {index}", value, other)


def _compare_parameters(ours: ULog, theirs: PyULog, result: Comparison) -> None:
    _compare_dicts("parameter", ours.parameters, theirs.initial_parameters, result)
    defaults = [ours.system_defaults, ours.configuration_defaults]
    for group, values in enumerate(defaults):
        other = theirs.get_default_parameters(group)
        _compare_dicts(f"default {group} of parameter", values, other, result)

    changes = theirs.changed_parameters
    result.expect_equal("parameter changes", len(ours.changed_parameters), len(changes))
    for change, (moment, name, value) in zip(
        ours.changed_parameters, changes, strict=False
    ):
        result.expect_equal("parameter change", change[:2], (name, value))
        result.forms["change time"] += 1
        result.changes += 1
        low, high = change.not_before, change.not_after
        result.changes_at_start += moment == low
        result.changes_inside += (low is None or low <= moment) and (
            high is None or moment <= high
        )
        result.changes_reversed += low is not None and high is not None and low > high


def _compare_texts(ours: ULog, theirs: PyULog, result: Comparison) -> None:
    plain = [text for text in ours.texts if text.tag is None]
    tagged: dict[int, list[Any]] = {}
    for text in ours.texts:
        if text.tag is not None:
            tagged.setdefault(text.tag, []).append(text)
    pairs = [("texts", plain, theirs.logged_messages)]
    for tag in sorted(tagged.keys() | theirs.logged_messages_tagged.keys()):
        others = theirs.logged_messages_tagged.get(tag, [])
        pairs.append((f"texts with tag {tag}", tagged.get(tag, []), others))
    for label, values, others in pairs:
        result.expect_equal(f"number of {label}", len(values), len(others))
        for text, other in zip(values, others, strict=False):
            result.forms["level"] += 1
            result.expect_equal(
                label,
                (text.timestamp, text.level, text.text),
                (
                    other.timestamp,
                    other.log_level - ord("0"),
                    _same_form(text.text, other.message, result),
                ),
            )


def best_time(read: Callable[[str], object], path: Path) -> float:
    """Return the shortest time of several runs in seconds."""
    times = []
    for _ in range(ROUNDS):
        start = time.perf_counter()
        read(str(path))
        times.append(time.perf_counter() - start)
    return min(times)


def main(arguments: Sequence[str] | None = None) -> int:
    """Compare all logs in data/ and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument("files", nargs="*", type=Path, help="logs, default: data/*.ulg")
    paths = parser.parse_args(arguments).files or sorted(DATA_FOLDER.glob("*.ulg"))
    if not paths:
        print("no logs found, run scripts/download_logs.py first", file=sys.stderr)
        return 1

    print(f"{platform.platform()}, Python {platform.python_version()}")
    print("log       size (MB)  ours (s)  pyulog (s)  ratio  fields  differences")
    total = Comparison()
    ours_total = theirs_total = 0.0
    ratios = []
    notes: list[str] = []
    for path in paths:
        log, other = read_ulog(path), PyULog(str(path))
        result = compare(log, other)
        ours_time, theirs_time = best_time(read_ulog, path), best_time(PyULog, path)
        ours_total += ours_time
        theirs_total += theirs_time
        ratios.append(ours_time / theirs_time)
        short = path.stem[:8]
        print(
            f"{short}  {path.stat().st_size / 1e6:>9.1f}  {ours_time:>8.2f}  "
            f"{theirs_time:>10.2f}  {ratios[-1]:>5.2f}  {result.fields:>6}  "
            f"{len(result.differences):>11}",
            flush=True,
        )
        notes.append(_describe(short, log, other))
        notes += [f"  difference: {text}" for text in result.differences[:20]]
        notes += [f"  warning: {text}" for text in log.warnings]
        for name in (
            "fields",
            "values",
            "other_items",
            "different_fields",
            "changes",
            "changes_inside",
            "changes_at_start",
            "changes_reversed",
        ):
            setattr(total, name, getattr(total, name) + getattr(result, name))
        total.forms += result.forms
        total.differences += result.differences

    print("\n" + "\n".join(notes))
    equal = total.fields - total.different_fields
    print(f"\nlogs:                {len(paths)}")
    print(f"equal topic fields:  {equal} of {total.fields}")
    print(f"values in them:      {total.values}")
    print(f"other items:         {total.other_items}")
    print(f"all differences:     {len(total.differences)}")
    print(
        f"time:                {ours_total:.2f} s here, {theirs_total:.2f} s in pyulog"
    )
    print(
        f"time ratio:          {ours_total / theirs_total:.2f} in total, "
        f"{min(ratios):.2f} to {max(ratios):.2f} for single logs"
    )
    print(
        f"parameter changes:   {total.changes}, time of pyulog inside our limits: "
        f"{total.changes_inside}, equal to not_before: {total.changes_at_start}, "
        f"limits in reverse order: {total.changes_reversed}"
    )
    print("different forms:")
    for name, text in FORMS.items():
        print(f"  {total.forms[name]:>7}  {text}")
    return 1 if total.differences else 0


def _describe(short: str, log: ULog, other: PyULog) -> str:
    updates = sum(
        len(records)
        for key, records in log.topics.items()
        if key.name == "parameter_update"
    )
    return (
        f"{short}: {px4_version(log)}, appended parts: "
        f"{len(log.appended_offsets)}, dropouts: {len(log.dropouts)}, "
        f"parameter changes: {len(log.changed_parameters)}, "
        f"parameter_update records: {updates}, "
        f"pyulog reports damage: {'yes' if other.file_corruption else 'no'}"
    )


if __name__ == "__main__":
    sys.exit(main())
