"""Tests for the source package check. They do not need a network connection."""

import io
import tarfile
from pathlib import Path

from check_sdist import REQUIRED, find_problems, packaged_files


def test_tracked_files_and_generated_metadata_are_fine() -> None:
    assert find_problems(REQUIRED | {"PKG-INFO"}, REQUIRED | {"other.md"}) == []


def test_untracked_files_are_reported() -> None:
    packaged = REQUIRED | {"notes.md", ".private/settings.json"}

    assert find_problems(packaged, REQUIRED) == [
        "not tracked by git: .private/settings.json",
        "not tracked by git: notes.md",
    ]


def test_missing_files_are_reported() -> None:
    assert find_problems(REQUIRED - {"LICENSE"}, REQUIRED) == [
        "missing from the package: LICENSE"
    ]


def test_packaged_files_removes_the_top_folder(tmp_path: Path) -> None:
    archive = tmp_path / "yuva.tar.gz"
    with tarfile.open(archive, "w:gz") as package:
        for name in ["yuva-0.0.1/LICENSE", "yuva-0.0.1/src/yuva/cli.py"]:
            package.addfile(tarfile.TarInfo(name), io.BytesIO())

    assert packaged_files(archive) == {"LICENSE", "src/yuva/cli.py"}
