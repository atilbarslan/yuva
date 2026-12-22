"""Tests for the style check script."""

import subprocess
from pathlib import Path

import pytest
from check_style import check_text, main


def errors(source: str, suffix: str = ".md") -> list[tuple[int, str]]:
    return [
        (finding.line, finding.message.split(":")[0])
        for finding in check_text(source, suffix)
        if finding.is_error
    ]


def warning_lines(source: str, suffix: str = ".md") -> list[int]:
    return [f.line for f in check_text(source, suffix) if not f.is_error]


@pytest.mark.parametrize(
    ("text", "rule"),
    [
        ("One \u2014 two", "em dash (U+2014)"),
        ("Pages 1\u20132", "en dash (U+2013)"),
        ("Red, green, and blue", 'comma before "and"'),
        ("It works, And it is fast", 'comma before "and"'),
        ("Red, green,\nand blue", 'comma before "and"'),
        ("Red, green, **and** blue", 'comma before "and"'),
        ("---", "decorative line"),
        ("  -----  ", "decorative line"),
        ("Done \U0001f680", "emoji"),
        ("Done \u2705", "emoji"),
    ],
)
def test_error_rules(text: str, rule: str) -> None:
    assert errors(f"First line.\n\n{text}\n") == [(3, rule)]


@pytest.mark.parametrize(
    "word",
    [
        "seamless",
        "Seamlessly",
        "robust",
        "robustness",
        "cutting-edge",
        "cutting edge",
        "leverage",
        "leveraging",
        "powerful",
        "comprehensive",
        "delve",
        "delving",
        "unleash",
        "game-changer",
        "game-changing",
        "holistic",
        "holistically",
        "meticulous",
        "meticulously",
        "streamline",
        "streamlined",
        "streamlining",
    ],
)
def test_banned_words(word: str) -> None:
    assert errors(f"A {word} tool.") == [(1, "banned word")]


@pytest.mark.parametrize(
    "text",
    [
        "The character U+2014 is not allowed.",
        "A well-known tool - with a hyphen.",
        "Red, green and blue",
        "Windows, Android",
        "One,\n\nand a new paragraph",
        "| a | b |\n|---|---|\n| 1 | 2 |",
        "Do not use emoji.",
        "The power is full.",
        "Rigorous tests are crucial to ensure this.",
    ],
)
def test_allowed_text(text: str) -> None:
    assert errors(text) == []


@pytest.mark.parametrize(
    "text",
    [
        "```\nrobust, and \u2014\n---\n```",
        "~~~text\nrobust\n```\nrobust\n~~~",
        "````\n```\nrobust\n```\n````",
        "- item\n  ```\n  robust\n  ```",
        "Do not write `robust` here.",
        "Do not write ``a ` robust`` here.",
    ],
)
def test_markdown_code_is_skipped(text: str) -> None:
    assert errors(text) == []


def test_text_after_code_is_checked_with_the_right_line() -> None:
    assert errors("```\ncode\n```\n`x` is robust") == [(4, "banned word")]


def test_unpaired_backtick_does_not_hide_the_next_paragraph() -> None:
    assert errors("One ` here.\n\nrobust\n\nTwo ` here.") == [(3, "banned word")]


def test_python_reads_comments_and_docstrings_only() -> None:
    source = '''"""A robust module."""

NAME = "robust"


def run() -> str:
    """First line.

    Red, green, and blue.
    """
    # A powerful comment
    return "a, and b"  # seamless
'''
    assert errors(source, ".py") == [
        (1, "banned word"),
        (9, 'comma before "and"'),
        (11, "banned word"),
        (12, "banned word"),
    ]


def test_python_reads_texts_below_fields_and_variables() -> None:
    source = '''LIMIT = 5
"""A robust limit."""


class Log:
    size: int
    """The size, and more."""
    name: str = "robust"
'''
    assert errors(source, ".py") == [
        (2, "banned word"),
        (7, 'comma before "and"'),
    ]


@pytest.mark.parametrize(
    "line", ['"""A robust text."""  # fine', '"""Fine."""  # a robust comment']
)
def test_python_docstring_and_comment_on_one_line(line: str) -> None:
    assert errors(line + "\n", ".py") == [(1, "banned word")]


def test_python_comma_and_across_comment_lines() -> None:
    assert errors("# Red, green,\n# and blue\n", ".py") == [(1, 'comma before "and"')]


def test_python_decorative_comment() -> None:
    assert errors("# ---\nx = 1\n", ".py") == [(1, "decorative line")]


def test_long_sentence_limit_is_25_words() -> None:
    assert warning_lines("word " * 24 + "end.") == []
    assert warning_lines("word " * 25 + "end.") == [1]


def test_long_sentence_is_found_across_lines() -> None:
    text = "Short one. " + "word " * 13 + "\n" + "word " * 13 + "end."
    assert warning_lines(text) == [1]


def test_list_items_and_table_cells_are_separate_sentences() -> None:
    half = "word " * 15
    assert warning_lines(f"- {half}\n- {half}\n") == []
    assert warning_lines(f"| {half}| {half}|\n") == []


def make_repo(root: Path, files: dict[str, str]) -> None:
    subprocess.run(["git", "init", "-q"], cwd=root, check=True)
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    subprocess.run(["git", "add", "."], cwd=root, check=True)


def test_main_fails_on_an_error(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_repo(tmp_path, {"bad.md": "Fine.\nA robust tool.\n"})

    assert main(tmp_path) == 1
    assert "bad.md:2: error: banned word: 'robust'" in capsys.readouterr().out


def test_main_passes_with_a_warning(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_repo(tmp_path, {"long.md": "word " * 26})

    assert main(tmp_path) == 0
    assert "long.md:1: warning: long sentence: 26 words" in capsys.readouterr().out


def test_main_outside_of_a_git_repo(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(tmp_path) == 1
    message = capsys.readouterr().err
    assert "error: git cannot list the files" in message
    assert "Run this script in a clone of the repo." in message


def test_main_ignores_files_that_git_does_not_track(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_repo(tmp_path, {"good.md": "Fine.\n", "other.txt": "robust"})
    (tmp_path / "untracked.md").write_text("robust")

    assert main(tmp_path) == 0
    assert "1 files checked" in capsys.readouterr().out
