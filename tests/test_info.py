"""Tests for the "yuva info" command."""

from pathlib import Path

import pytest
from ulog_builder import FIXTURES, fmt, header, info, subscribe, text

from yuva.cli import main
from yuva.info import describe, px4_version
from yuva.ulog import parse_ulog


def test_info_output(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["info", str(FIXTURES / "full.ulg")]) == 0
    assert (
        capsys.readouterr().out
        == """\
PX4 version:  v1.14.3 (release), git 7f65e01
Logged time:  2.5 s (0 min 2 s)
Parameters:   2
Dropouts:     2, 25 ms in total

Topics:       2
  name     multi_id  samples  rate (Hz)
  battery         0        1    unknown
  cpu             0        3        0.8

Warnings:     0
"""
    )


def test_info_shows_warnings_and_still_succeeds(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["info", str(FIXTURES / "damaged.ulg")]) == 0
    output = capsys.readouterr().out
    assert "Warnings:     2\n  file is damaged: 34 bytes were skipped" in output


def test_info_for_an_empty_log() -> None:
    output = describe(parse_ulog(header()))

    assert "PX4 version:  unknown" in output
    assert "Logged time:  unknown" in output
    assert "Topics:       0" in output


def test_logged_time_of_a_log_with_only_text_messages() -> None:
    log = parse_ulog(
        header(timestamp=1_000_000)
        + text("6", 3_500_000, b"later")
        + text("6", 2_000_000, b"earlier")
    )

    assert "Logged time:  2.5 s (0 min 2 s)" in describe(log)


def test_bool_is_not_a_version_number() -> None:
    assert px4_version(parse_ulog(header() + info("bool ver_sw_release", b"\1"))) == (
        "unknown"
    )


def test_topic_without_data() -> None:
    log = parse_ulog(header() + fmt("a:uint64_t timestamp;") + subscribe("a"))

    assert "  a            0        0    unknown" in describe(log)


@pytest.mark.parametrize(
    ("release", "text"),
    [
        (0x010402FF, "v1.4.2 (release)"),
        (0x010402C0, "v1.4.2 (RC)"),
        (0x01040280, "v1.4.2 (beta)"),
        (0x01040240, "v1.4.2 (alpha)"),
        (0x01040200, "v1.4.2 (development)"),
    ],
)
def test_version_types(release: int, text: str) -> None:
    value = release.to_bytes(4, "little")

    log = parse_ulog(header() + info("uint32_t ver_sw_release", value))

    assert px4_version(log) == text


def test_control_characters_are_not_printed() -> None:
    log = parse_ulog(header() + info("char[5] ver_sw", b"\x1b[31m"))

    assert "git ?[31m" in describe(log)


def test_info_for_a_missing_file(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["info", "missing.ulg"]) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "cannot open 'missing.ulg': No such file" in captured.err


def test_info_for_another_file_type(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "text.ulg"
    path.write_text("hello")

    assert main(["info", str(path)]) == 1
    assert "not a ULog file" in capsys.readouterr().err
