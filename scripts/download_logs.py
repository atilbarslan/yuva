"""Download the public flight logs for the cross-check.

Without options, the script downloads the logs from docs/crosscheck_logs.txt into
data/ and checks their SHA-256 sums. A file with a wrong sum is downloaded again.
Git ignores the data/ folder. The logs belong to other people, so they must not
enter the repo.

With --select, it makes a new selection from the public list of PX4 Flight Review
and writes docs/crosscheck_logs.txt. This can take more than half an hour. Do not
run it again to get other results. The selection does not look at the result of our
reader. The rule is:

1. Take only logs that have a PX4 version from v1.5 to v1.18, last between 1 and 20
   minutes and do not come from a simulator.
2. For each of these 14 versions, take one quadrotor and one vehicle of another
   type. Prefer types that were chosen least often so far.
3. Add two logs with appended data. Search for them in the logs that their owners
   rated as a crash caused by software or hardware.
4. No vehicle is used twice. No file is larger than 50 MB.
5. If several logs fit, take the one with the lowest SHA-256 sum of its log ID.
   This order is random but always the same.

Both modes send one request at a time and at most 10 requests per minute.
"""

import argparse
import gzip
import hashlib
import json
import re
import shutil
import sys
import time
import urllib.request
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from http.client import HTTPResponse
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
LIST_FILE = ROOT / "docs" / "crosscheck_logs.txt"
DATA_FOLDER = ROOT / "data"

LIST_URL = "https://review.px4.io/dbinfo"
DOWNLOAD_URL = "https://review.px4.io/download?log="
USER_AGENT = "yuva-crosscheck"
# At most 10 requests per minute. This is the time between two requests in seconds.
REQUEST_INTERVAL = 6.0

MINOR_VERSIONS = range(5, 19)
MIN_SECONDS = 60
MAX_SECONDS = 20 * 60
MAX_BYTES = 50 * 1000 * 1000
APPENDED_LOGS = 2
CRASH_RATING = "crash_sw_hw"
UNCLEAR_TYPES = ("unknown type", "Generic")
# The header has 16 bytes. The flag bits message starts after it.
FLAG_BITS_TYPE = 18
INCOMPAT_FLAGS = 27

LIST_HEADER = """\
# Public logs from PX4 Flight Review (https://logs.px4.io), license CC-BY.
# The logs are not in this repo. scripts/download_logs.py downloads them.
# It also explains how they were selected.
# log ID, SHA-256, size in bytes, PX4 version, vehicle type
"""


class Entry(NamedTuple):
    """One log in the public list."""

    log_id: str
    release: str
    vehicle_type: str
    vehicle: str
    seconds: int
    hardware: str
    airframe: str
    rating: str

    @property
    def order(self) -> str:
        return hashlib.sha256(self.log_id.encode()).hexdigest()

    @property
    def minor_version(self) -> int | None:
        """The 14 in v1.14.3. None if the major version is not 1."""
        match = re.match(r"v1\.(\d+)\.", self.release)
        return int(match[1]) if match else None

    @property
    def is_simulation(self) -> bool:
        text = f"{self.hardware} {self.airframe}".upper()
        return "SITL" in text or "SIMULAT" in text or "_SIM" in text


class ListedLog(NamedTuple):
    """One line of docs/crosscheck_logs.txt."""

    log_id: str
    sha256: str
    size: int
    release: str
    vehicle_type: str


def parse_entries(content: bytes) -> list[Entry]:
    """Read the public list. The server sends it as compressed JSON."""
    if content.startswith(b"\x1f\x8b"):
        content = gzip.decompress(content)
    return [
        Entry(
            log_id=item["log_id"],
            release=item["ver_sw_release"].split(" ")[0],
            vehicle_type=item["mav_type"],
            vehicle=item["vehicle_uuid"],
            seconds=item["duration_s"],
            hardware=item["sys_hw"],
            airframe=item["airframe_type"],
            rating=item["rating"],
        )
        for item in json.loads(content)
    ]


def select(
    entries: Iterable[Entry],
    is_small: Callable[[Entry], bool],
    find_appended: Callable[[list[Entry]], Iterable[Entry]],
) -> list[Entry]:
    """Apply the selection rule from the top of this file."""
    ordered = sorted(
        (
            entry
            for entry in entries
            if entry.minor_version in MINOR_VERSIONS
            and entry.seconds <= MAX_SECONDS
            and entry.vehicle_type not in UNCLEAR_TYPES
            and not entry.is_simulation
        ),
        key=lambda entry: entry.order,
    )
    chosen: list[Entry] = []

    def take(candidates: Iterable[Entry], count: int) -> None:
        for entry in candidates:
            if entry.vehicle not in {c.vehicle for c in chosen} and is_small(entry):
                chosen.append(entry)
                count -= 1
                # Stop at once. The next candidate could cost many requests.
                if count == 0:
                    return

    # The logs with appended data are rare, so they come first.
    take(find_appended([e for e in ordered if e.rating == CRASH_RATING]), APPENDED_LOGS)

    long_enough = [entry for entry in ordered if entry.seconds >= MIN_SECONDS]
    for minor in MINOR_VERSIONS:
        group = [entry for entry in long_enough if entry.minor_version == minor]
        take((e for e in group if e.vehicle_type == "Quadrotor"), 1)
        used = Counter(entry.vehicle_type for entry in chosen)
        others = [entry for entry in group if entry.vehicle_type != "Quadrotor"]
        # The sort is stable, so equal types keep the order of rule 5.
        take(sorted(others, key=lambda entry: used[entry.vehicle_type]), 1)
    return chosen


class Pace:
    """Keeps the time between two requests."""

    def __init__(self) -> None:
        self._next_start = 0.0

    def wait(self) -> None:
        """Wait until the next request is allowed."""
        delay = self._next_start - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        self._next_start = time.monotonic() + REQUEST_INTERVAL


PACE = Pace()


def send(url: str, method: str = "GET", **headers: str) -> HTTPResponse:
    """Send one request. Every request of this script goes through here."""
    PACE.wait()
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, **headers}, method=method
    )
    response: HTTPResponse = urllib.request.urlopen(request, timeout=60)
    return response


def open_url(url: str, **headers: str) -> bytes:
    """Load a small answer from the server."""
    with send(url, **headers) as response:
        return response.read()


def file_size(entry: Entry) -> int:
    """Ask the server for the size of a log. 0 means that the log is missing."""
    try:
        with send(DOWNLOAD_URL + entry.log_id, method="HEAD") as response:
            return int(response.headers.get("Content-Length", 0))
    except OSError:
        return 0


def has_appended_data(entry: Entry) -> bool:
    """Look only at the first bytes of a log."""
    try:
        start = open_url(DOWNLOAD_URL + entry.log_id, Range="bytes=0-58")
    except OSError:
        return False
    return (
        len(start) > INCOMPAT_FLAGS
        and start[FLAG_BITS_TYPE] == ord("B")
        and bool(start[INCOMPAT_FLAGS] & 1)
    )


def find_appended_online(entries: list[Entry]) -> Iterator[Entry]:
    """Yield the logs that have appended data. Look at a log only when needed."""
    for entry in entries:
        if has_appended_data(entry):
            yield entry


def read_list(path: Path = LIST_FILE) -> list[ListedLog]:
    """Read docs/crosscheck_logs.txt."""
    logs = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            log_id, sha256, size, release, vehicle_type = line.split(", ")
            logs.append(ListedLog(log_id, sha256, int(size), release, vehicle_type))
    return logs


def write_list(logs: Iterable[ListedLog], path: Path = LIST_FILE) -> None:
    """Write docs/crosscheck_logs.txt."""
    lines = [", ".join(map(str, log)) + "\n" for log in logs]
    path.write_text(LIST_HEADER + "".join(lines), encoding="utf-8")


def sha256_of(path: Path) -> str:
    """Return the SHA-256 sum of a file."""
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def download(log_id: str, sha256: str | None = None) -> Path:
    """Download one log into data/ if a good copy is not there yet.

    Without a SHA-256 sum, a file that is already there cannot be checked. It is
    downloaded again.
    """
    if not re.fullmatch(r"[0-9a-f-]{36}", log_id):
        raise ValueError(f"log ID is not valid: {log_id!r}")
    path = DATA_FOLDER / f"{log_id}.ulg"
    if path.exists():
        if sha256_of(path) == sha256:
            return path
        reason = (
            "has no known SHA-256 sum" if sha256 is None else "has a wrong SHA-256 sum"
        )
        print(f"{path.name} {reason}, downloading it again", flush=True)
    DATA_FOLDER.mkdir(exist_ok=True)
    # An interrupted download must not look like a complete file.
    part = path.with_suffix(".part")
    try:
        _save(DOWNLOAD_URL + log_id, part)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    print(f"downloaded {path.name}: {path.stat().st_size / 1e6:.1f} MB", flush=True)
    return path


def _save(url: str, path: Path) -> None:
    """Write the answer of the server to a file in small pieces."""
    with send(url) as response, path.open("wb") as file:
        shutil.copyfileobj(response, file)
        size = file.tell()
        expected = response.headers.get("Content-Length")
    # Python does not report a connection that ends too early in this case.
    if expected is not None and size != int(expected):
        raise OSError(f"download ended after {size} of {expected} bytes: {url}")


def make_selection() -> None:
    """Select the logs, download them and write the list."""
    print("loading the public list", flush=True)
    entries = parse_entries(open_url(LIST_URL))
    print(f"{len(entries)} logs in the list, selecting", flush=True)
    chosen = select(
        entries, lambda entry: 0 < file_size(entry) <= MAX_BYTES, find_appended_online
    )
    known = (
        {log.log_id: log.sha256 for log in read_list()} if LIST_FILE.exists() else {}
    )
    paths = [download(entry.log_id, known.get(entry.log_id)) for entry in chosen]
    write_list(
        ListedLog(
            entry.log_id,
            sha256_of(path),
            path.stat().st_size,
            entry.release,
            entry.vehicle_type,
        )
        for entry, path in zip(chosen, paths, strict=True)
    )
    print(f"wrote {len(chosen)} logs to {LIST_FILE.relative_to(ROOT)}")


def download_listed() -> int:
    """Download all listed logs and check them. Return the exit code."""
    logs = read_list()
    paths = [download(log.log_id, log.sha256) for log in logs]
    wrong = [
        path.name
        for log, path in zip(logs, paths, strict=True)
        if sha256_of(path) != log.sha256
    ]
    for name in wrong:
        print(f"error: {name} has a wrong SHA-256 sum", file=sys.stderr)
    print(f"{len(logs)} logs checked, {len(wrong)} wrong")
    return 1 if wrong else 0


def main() -> int:
    """Run the script and return the exit code."""
    parser = argparse.ArgumentParser(description=__doc__.partition("\n")[0])
    parser.add_argument(
        "--select", action="store_true", help="make a new selection of logs"
    )
    if parser.parse_args().select:
        make_selection()
        return 0
    return download_listed()


if __name__ == "__main__":
    sys.exit(main())
