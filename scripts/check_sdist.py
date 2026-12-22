"""Check that the source package holds only files that git tracks.

Hatchling does not read the local exclude list of git. Without a check, a
private local file could end up in the package.

The script builds the package twice. The first build uses this folder as it is.
The second build uses a copy with extra untracked files in it. CI starts from a
clean checkout, so only the second build can find a problem there.

It installs the build backend from pyproject.toml into a temporary folder.
"""

import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import tomllib
from pathlib import Path

REQUIRED = {"LICENSE", "README.md", "pyproject.toml", "src/yuva/__init__.py"}
# The build backend writes this file itself.
GENERATED = {"PKG-INFO"}
# These names stand for any private file or folder in the top folder.
UNTRACKED_EXAMPLES = ["PRIVATE_NOTES.md", ".private/settings.json"]


def find_problems(packaged: set[str], tracked: set[str]) -> list[str]:
    """Compare the files in the package with the files that git tracks."""
    extra = packaged - tracked - GENERATED
    missing = REQUIRED - packaged
    return [f"not tracked by git: {name}" for name in sorted(extra)] + [
        f"missing from the package: {name}" for name in sorted(missing)
    ]


def tracked_files(root: Path) -> set[str]:
    """List all files that git tracks."""
    output = subprocess.run(
        ["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True
    ).stdout.decode()
    return {name for name in output.split("\0") if name}


def packaged_files(archive: Path) -> set[str]:
    """List the files in a source package without the top folder name."""
    with tarfile.open(archive) as package:
        return {
            member.name.partition("/")[2]
            for member in package.getmembers()
            if not member.isdir()
        }


def install_backend(root: Path, target: Path) -> None:
    """Install the build requirements from pyproject.toml into a folder."""
    config = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    subprocess.run(
        [sys.executable, "-m", "pip", "install", "--quiet", "--target", str(target)]
        + ["--disable-pip-version-check", *config["build-system"]["requires"]],
        check=True,
    )


def build_sdist(root: Path, backend: Path, output: Path) -> Path:
    """Build the source package and return its path."""
    output.mkdir()
    code = "import sys, hatchling.build as b; b.build_sdist(sys.argv[1])"
    subprocess.run(
        [sys.executable, "-c", code, str(output)],
        cwd=root,
        env={**os.environ, "PYTHONPATH": str(backend)},
        check=True,
    )
    return next(output.glob("*.tar.gz"))


def copy_with_untracked_files(root: Path, target: Path, tracked: set[str]) -> None:
    """Copy the tracked files and add files that git does not track."""
    for name in tracked:
        if (root / name).is_file():
            (target / name).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(root / name, target / name)
    for name in UNTRACKED_EXAMPLES:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        (target / name).write_text("private\n", encoding="utf-8")


def main() -> int:
    """Build both packages, check them and return the exit code."""
    root = Path(__file__).resolve().parents[1]
    tracked = tracked_files(root)
    failed = False
    with tempfile.TemporaryDirectory() as folder:
        temp = Path(folder)
        install_backend(root, temp / "backend")
        copy_with_untracked_files(root, temp / "copy", tracked)
        for label, source in [("this folder", root), ("test copy", temp / "copy")]:
            archive = build_sdist(
                source, temp / "backend", temp / f"out-{source == root}"
            )
            files = packaged_files(archive)
            problems = find_problems(files, tracked)
            failed = failed or bool(problems)
            print(f"{label}: {len(files)} files, {len(problems)} problems")
            for problem in problems:
                print(f"  error: {problem}")
            for name in sorted(files):
                print(f"  {name}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
