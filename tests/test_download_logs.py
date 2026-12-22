"""Tests for the selection of the public logs. They do not use the network."""

import gzip
import hashlib
import io
import json
import time
import urllib.request
from collections.abc import Iterator
from email.message import Message
from pathlib import Path

import download_logs
import pytest
from download_logs import (
    MINOR_VERSIONS,
    Entry,
    ListedLog,
    Pace,
    download,
    file_size,
    find_appended_online,
    has_appended_data,
    parse_entries,
    read_list,
    select,
    write_list,
)


def entry(number: int, minor: int = 14, kind: str = "Quadrotor") -> Entry:
    return Entry(
        log_id=f"log{number}",
        release=f"v1.{minor}.0",
        vehicle_type=kind,
        vehicle=f"vehicle{number}",
        seconds=100,
        hardware="PX4_FMU_V5",
        airframe="",
        rating="",
    )


def choose(entries: list[Entry], small: bool = True) -> list[Entry]:
    return select(entries, lambda _: small, lambda _: [])


def test_parse_entries() -> None:
    item = {
        "log_id": "a",
        "ver_sw_release": "v1.14.3 255",
        "mav_type": "Quadrotor",
        "vehicle_uuid": "b",
        "duration_s": 5,
        "sys_hw": "PX4_SITL",
        "airframe_type": "",
        "rating": "good",
    }
    content = json.dumps([item]).encode()

    (parsed,) = parse_entries(content)

    assert parse_entries(gzip.compress(content)) == [parsed]
    assert (parsed.release, parsed.minor_version) == ("v1.14.3", 14)
    assert parsed.is_simulation


def test_two_logs_for_each_version() -> None:
    kinds = ["Quadrotor", "Fixed Wing", "Hexarotor"]
    entries = [
        entry(minor * 100 + i, minor, kinds[i % 3])
        for minor in range(3, 22)
        for i in range(12)
    ]

    chosen = choose(entries)

    assert len(chosen) == 2 * len(MINOR_VERSIONS)
    for minor in MINOR_VERSIONS:
        first, second = [e for e in chosen if e.minor_version == minor]
        assert (first.vehicle_type == "Quadrotor") != (
            second.vehicle_type == "Quadrotor"
        )
    # Types that were used less often come first, so both get the same share.
    others = [e.vehicle_type for e in chosen if e.vehicle_type != "Quadrotor"]
    assert others.count("Fixed Wing") == others.count("Hexarotor") == 7


def test_the_order_does_not_depend_on_the_list() -> None:
    entries = [entry(i) for i in range(20)]

    assert choose(entries) == choose(entries[::-1])
    assert choose(entries) == [min(entries, key=lambda e: e.order)]


@pytest.mark.parametrize(
    "change",
    [
        {"seconds": 59},
        {"seconds": 1201},
        {"hardware": "PX4_SITL"},
        {"airframe": "Simulation"},
        {"vehicle_type": "Generic"},
        {"release": "v2.14.0"},
        {"release": ""},
    ],
)
def test_logs_that_do_not_fit(change: dict[str, object]) -> None:
    assert choose([entry(1)._replace(**change)]) == []  # type: ignore[arg-type]


def test_large_logs_and_used_vehicles_are_left_out() -> None:
    first, second = entry(1, 13), entry(2, 14)._replace(vehicle="vehicle1")

    assert choose([first, second]) == [first]
    assert choose([first], small=False) == []


def test_logs_with_appended_data_come_first() -> None:
    crashes = [entry(i)._replace(rating="crash_sw_hw") for i in range(5)]
    seen: list[Entry] = []

    def find(entries: list[Entry]) -> list[Entry]:
        seen.extend(entries)
        return entries

    chosen = select([*crashes, entry(9)], lambda _: True, find)

    assert set(seen) == set(crashes)
    assert chosen[:2] == seen[:2]


def test_the_search_for_appended_data_stops_early(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    crashes = [entry(i)._replace(rating="crash_sw_hw") for i in range(50)]
    crashes.sort(key=lambda e: e.order)
    asked: list[Entry] = []

    def has_appended_data(candidate: Entry) -> bool:
        asked.append(candidate)
        return candidate in (crashes[3], crashes[6], crashes[9])

    monkeypatch.setattr(download_logs, "has_appended_data", has_appended_data)

    chosen = select(crashes, lambda _: True, find_appended_online)

    assert chosen[:2] == [crashes[3], crashes[6]]
    assert asked == crashes[:7]


LOG_ID = "a" * 36
CONTENT = b"new content" * 100_000
SHA256 = hashlib.sha256(CONTENT).hexdigest()


class Answer(io.BytesIO):
    """An answer of the server. It counts how much is read at once."""

    def __init__(self, content: bytes, length: int) -> None:
        super().__init__(content)
        self.headers = Message()
        self.headers["Content-Length"] = str(length)
        self.largest = 0

    def read(self, size: int | None = -1, /) -> bytes:
        piece = super().read(size)
        self.largest = max(self.largest, len(piece))
        return piece


@pytest.fixture
def server(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[list[Answer]]:
    """Gives the prepared answers and uses a temporary data folder."""
    answers: list[Answer] = []
    monkeypatch.setattr(download_logs, "PACE", Pace())
    monkeypatch.setattr(download_logs, "DATA_FOLDER", tmp_path / "data")
    monkeypatch.setattr(urllib.request, "urlopen", lambda *_, **__: answers.pop(0))
    yield answers
    assert answers == []


def test_at_most_10_requests_per_minute(
    server: list[Answer], monkeypatch: pytest.MonkeyPatch
) -> None:
    """All three kinds of requests share one limit."""
    now = 100.0
    starts: list[float] = []

    def sleep(seconds: float) -> None:
        nonlocal now
        now += seconds

    def urlopen(*_: object, **__: object) -> Answer:
        nonlocal now
        starts.append(now)
        now += 1.5  # the time that the answer takes
        return Answer(CONTENT, len(CONTENT))

    monkeypatch.setattr(time, "monotonic", lambda: now)
    monkeypatch.setattr(time, "sleep", sleep)
    monkeypatch.setattr(urllib.request, "urlopen", urlopen)

    for number in range(10):
        file_size(entry(number))
        has_appended_data(entry(number))
        download(f"{number:036}")

    assert len(starts) == 30
    # The first request starts at once. The others keep the distance.
    assert starts == [100.0 + 6 * index for index in range(30)]


def test_no_wait_after_a_long_break(monkeypatch: pytest.MonkeyPatch) -> None:
    times = iter([100.0, 100.0, 500.0, 500.0])
    monkeypatch.setattr(time, "monotonic", lambda: next(times))
    monkeypatch.setattr(time, "sleep", lambda _: pytest.fail("no wait is needed"))

    pace = Pace()
    pace.wait()
    pace.wait()


def test_download_in_pieces(server: list[Answer]) -> None:
    answer = Answer(CONTENT, len(CONTENT))
    server.append(answer)

    path = download(LOG_ID, SHA256)

    assert path.read_bytes() == CONTENT
    assert answer.largest < len(CONTENT)
    assert list(path.parent.iterdir()) == [path]
    # The second call finds a good file and sends no request.
    assert download(LOG_ID, SHA256) == path


@pytest.mark.parametrize("sha256", [SHA256, None])
def test_a_wrong_or_unknown_file_is_downloaded_again(
    server: list[Answer], capsys: pytest.CaptureFixture[str], sha256: str | None
) -> None:
    path = download_logs.DATA_FOLDER / f"{LOG_ID}.ulg"
    path.parent.mkdir()
    path.write_bytes(b"old")
    server.append(Answer(CONTENT, len(CONTENT)))

    download(LOG_ID, sha256)

    assert path.read_bytes() == CONTENT
    assert "SHA-256 sum, downloading it again" in capsys.readouterr().out


def test_an_interrupted_download_leaves_no_file(server: list[Answer]) -> None:
    server.append(Answer(CONTENT[:500], len(CONTENT)))

    with pytest.raises(OSError, match="ended after 500 of"):
        download(LOG_ID, SHA256)

    assert list(download_logs.DATA_FOLDER.iterdir()) == []


def test_list_file(tmp_path: Path) -> None:
    logs = [ListedLog("a", "b" * 64, 5, "v1.14.0", "Fixed Wing")]

    write_list(logs, tmp_path / "list.txt")

    assert read_list(tmp_path / "list.txt") == logs


def test_the_real_list_follows_the_rule() -> None:
    logs = read_list()

    assert len({log.log_id for log in logs}) == len(logs) == 30
    assert len({log.release.split(".")[1] for log in logs}) >= 5
    assert all(log.size <= 50_000_000 and len(log.sha256) == 64 for log in logs)


@pytest.mark.parametrize("log_id", ["", "../x", "a" * 36 + "\n", "A" * 36])
def test_wrong_log_ids_are_refused(log_id: str) -> None:
    with pytest.raises(ValueError, match="not valid"):
        download(log_id)
