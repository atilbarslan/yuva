"""The text report of the "yuva info" command."""

from yuva.ulog import ULog
from yuva.ulog.log import Records

MICROSECONDS = 1_000_000

# Spec section "'I': Information Message": the last byte of ver_sw_release.
RELEASE_TYPES = [(255, "release"), (192, "RC"), (128, "beta"), (64, "alpha")]


def describe(log: ULog) -> str:
    """Describe a log in plain text."""
    lines = [
        f"PX4 version:  {px4_version(log)}",
        f"Logged time:  {_logged_time(log)}",
        f"Parameters:   {len(log.parameters)}",
        f"Dropouts:     {len(log.dropouts)}, {sum(log.dropouts)} ms in total",
        "",
        f"Topics:       {len(log.topics)}",
    ]
    if log.topics:
        width = max(len("name"), *(len(key.name) for key in log.topics))
        lines.append(f"  {'name':<{width}}  multi_id  samples  rate (Hz)")
        for key, records in sorted(log.topics.items()):
            lines.append(
                f"  {key.name:<{width}}  {key.multi_id:>8}  {len(records):>7}"
                f"  {_rate(records):>9}"
            )
    lines += ["", f"Warnings:     {len(log.warnings)}"]
    lines += [f"  {warning}" for warning in log.warnings]
    return "\n".join(_printable(line) for line in lines)


def px4_version(log: ULog) -> str:
    """Return the version number and the git hash as far as the log has them."""
    parts = []
    release = log.info.get("ver_sw_release")
    # A bool is also an int in Python.
    if isinstance(release, int) and not isinstance(release, bool):
        major, minor, patch, kind = (release & 0xFFFFFFFF).to_bytes(4, "big")
        name = next((name for low, name in RELEASE_TYPES if kind >= low), "development")
        parts.append(f"v{major}.{minor}.{patch} ({name})")
    git_hash = log.info.get("ver_sw")
    if isinstance(git_hash, str) and git_hash:
        parts.append(f"git {git_hash}")
    return ", ".join(parts) or "unknown"


def _logged_time(log: ULog) -> str:
    """The time from the start of logging to the last record.

    A log without records can still have text messages, so their time is used then.
    """
    ends = [int(data["timestamp"][-1]) for data in log.topics.values() if len(data)]
    ends = ends or [text.timestamp for text in log.texts]
    if not ends or max(ends) < log.start_timestamp:
        return "unknown"
    seconds = (max(ends) - log.start_timestamp) / MICROSECONDS
    minutes, rest = divmod(round(seconds), 60)
    return f"{seconds:.1f} s ({minutes} min {rest} s)"


def _rate(records: Records) -> str:
    """The mean rate between the first and the last record."""
    if len(records) < 2:
        return "unknown"
    span = int(records["timestamp"][-1]) - int(records["timestamp"][0])
    if span == 0:
        return "unknown"
    return f"{(len(records) - 1) * MICROSECONDS / span:.1f}"


def _printable(line: str) -> str:
    """Replace control characters. A file must not control the terminal."""
    return "".join(char if char.isprintable() else "?" for char in line)
