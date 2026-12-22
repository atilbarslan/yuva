"""Check the writing style of the text in this repo.

The script reads every Markdown file and Python file that git tracks. In Python
files it reads only the comments, the docstrings and other texts that stand alone.
Such a text often explains the field or the variable above it. In Markdown files it
skips code blocks and inline code.

Errors make the script fail. Long sentences are only listed as warnings.
The rules are explained in CONTRIBUTING.md.
"""

import ast
import io
import re
import subprocess
import sys
import tokenize
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

MAX_WORDS = 25

# Each pattern also matches common endings of the word.
BANNED_WORDS = re.compile(
    r"\b(?:seamless\w*|robust\w*|cutting[- ]edge|leverag\w*|powerful\w*"
    r"|comprehensive\w*|delv(?:e|es|ed|ing)|unleash\w*|game[- ]chang\w*"
    r"|holistic\w*|meticulous\w*|streamlin\w*)\b",
    re.IGNORECASE,
)
EMOJI = re.compile(
    "[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\u231a\u231b\u23e9-\u23fa\ufe0f]+"
)
# The comma and the word can be on two lines. A blank line between them ends the match.
COMMA_AND = re.compile(r",[^\S\n]*\n?[ \t>*_]*and\b", re.IGNORECASE)

ERROR_RULES = [
    (re.compile("\u2014"), "em dash (U+2014)"),
    (re.compile("\u2013"), "en dash (U+2013)"),
    (COMMA_AND, 'comma before "and"'),
    (re.compile(r"^[ \t]*-{3,}[ \t]*$", re.MULTILINE), "decorative line"),
    (BANNED_WORDS, "banned word"),
    (EMOJI, "emoji"),
]

FENCE = re.compile(r"^[ \t>]*(?:[-*+] |\d+\. )?[ \t]*(`{3,}|~{3,})(.*)$")
INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`)((?:(?!\n[ \t]*\n).)+?)(?<!`)\1(?!`)", re.S)
LINK_TARGET = re.compile(r"\]\([^)\n]*\)")
BLOCK_START = re.compile(r"^[ \t>]*(?:#{1,6} |[-*+] |\d+\. )")
QUOTES = re.compile(r"^[rRuU]*(\"\"\"|'''|\"|')")


class Finding(NamedTuple):
    """One style problem in one file."""

    line: int
    message: str
    is_error: bool


def markdown_prose(source: str) -> str:
    """Return the Markdown text without code. Line numbers stay the same."""
    lines: list[str] = []
    fence = ""
    for line in source.split("\n"):
        match = FENCE.match(line)
        if fence:
            if (
                match
                and match[1][0] == fence[0]
                and len(match[1]) >= len(fence)
                and not match[2].strip()
            ):
                fence = ""
            lines.append("")
        elif match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
            lines.append("")
        else:
            lines.append(line)

    # Inline code becomes one neutral word, so it still counts in a sentence.
    return INLINE_CODE.sub(lambda m: re.sub(r"[^\n]", "x", m[0]), "\n".join(lines))


def python_prose(source: str) -> str:
    """Return only comments and texts that stand alone, such as docstrings.

    Line numbers stay the same.
    """
    lines = [""] * (source.count("\n") + 2)

    for node in ast.walk(ast.parse(source)):
        if not (
            isinstance(node, ast.Expr)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            continue
        literal = ast.get_source_segment(source, node) or ""
        quote = QUOTES.match(literal)
        if quote:
            literal = literal[quote.end() :].removesuffix(quote[1])
        for offset, text in enumerate(literal.split("\n")):
            _add_text(lines, node.lineno - 1 + offset, text)

    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            _add_text(lines, token.start[0] - 1, token.string.lstrip("#"))

    return "\n".join(lines)


def _add_text(lines: list[str], index: int, text: str) -> None:
    """Add text to a line. A docstring and a comment can share one line."""
    lines[index] = f"{lines[index]} {text}" if lines[index] else text


def sentences(prose: str) -> Iterator[tuple[int, int]]:
    """Yield the first line number and the word count of each sentence."""
    start = 0
    count = 0
    for number, line in enumerate(LINK_TARGET.sub("]", prose).split("\n"), start=1):
        is_table = line.lstrip().startswith("|")
        if count and (not line.strip() or is_table or BLOCK_START.match(line)):
            yield start, count
            count = 0
        for cell in line.split("|") if is_table else [line]:
            for word in cell.split():
                if any(char.isalnum() for char in word):
                    start = start if count else number
                    count += 1
                if count and word.rstrip("\"')]*_").endswith((".", "!", "?")):
                    yield start, count
                    count = 0
            if is_table and count:
                yield start, count
                count = 0
    if count:
        yield start, count


def check_text(source: str, suffix: str) -> list[Finding]:
    """Check the content of one file. The suffix is ".md" or ".py"."""
    prose = markdown_prose(source) if suffix == ".md" else python_prose(source)
    findings = [
        Finding(prose.count("\n", 0, match.start()) + 1, f"{name}: {match[0]!r}", True)
        for pattern, name in ERROR_RULES
        for match in pattern.finditer(prose)
    ]
    findings += [
        Finding(line, f"long sentence: {count} words", False)
        for line, count in sentences(prose)
        if count > MAX_WORDS
    ]
    return sorted(findings)


def tracked_files(root: Path) -> list[Path]:
    """List the Markdown and Python files that git tracks."""
    output = subprocess.run(
        ["git", "ls-files", "-z", "--", "*.md", "*.py"],
        cwd=root,
        capture_output=True,
        check=True,
    ).stdout.decode()
    paths = [root / name for name in output.split("\0") if name]
    return [path for path in paths if path.is_file()]


def main(root: Path | None = None) -> int:
    """Check all files and return the exit code."""
    root = root or Path(__file__).resolve().parents[1]
    try:
        files = tracked_files(root)
    except FileNotFoundError:
        print("error: git is not installed or the folder is missing", file=sys.stderr)
        return 1
    except subprocess.CalledProcessError as error:
        reason = error.stderr.decode(errors="replace").strip()
        print(f"error: git cannot list the files in {root}: {reason}", file=sys.stderr)
        print("Run this script in a clone of the repo.", file=sys.stderr)
        return 1
    errors = warnings = 0
    for path in files:
        for finding in check_text(path.read_text(encoding="utf-8"), path.suffix):
            errors += finding.is_error
            warnings += not finding.is_error
            level = "error" if finding.is_error else "warning"
            name = path.relative_to(root)
            print(f"{name}:{finding.line}: {level}: {finding.message}")
    print(f"{len(files)} files checked: {errors} errors, {warnings} warnings")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
