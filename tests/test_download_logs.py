"""Tests for the selection of the public logs. They do not use the network."""

import gzip
import json
from pathlib import Path

import pytest
from download_logs import (
    MINOR_VERSIONS,
    Entry,
    ListedLog,
    download,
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
