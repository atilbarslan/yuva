"""Tests for the yuva command."""

import sys
import sysconfig
from importlib.metadata import version
from pathlib import Path
from subprocess import run

import pytest

from yuva import __version__
from yuva.cli import main


def test_version_prints_name_and_version(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])

    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"yuva {__version__}\n"


def test_installed_command_prints_version() -> None:
    """Run the real command, so a broken entry point fails this test."""
    name = "yuva.exe" if sys.platform == "win32" else "yuva"
    command = Path(sysconfig.get_path("scripts")) / name

    result = run([command, "--version"], capture_output=True, text=True, check=True)

    assert result.stdout == f"yuva {__version__}\n"


def test_package_metadata_matches_version() -> None:
    assert version("yuva") == __version__


def test_no_arguments_shows_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert "usage: yuva" in capsys.readouterr().out


def test_unknown_option_fails(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--unknown"])

    assert exit_info.value.code == 2
    assert "--unknown" in capsys.readouterr().err
