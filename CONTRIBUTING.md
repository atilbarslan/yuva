# Contributing

Thank you for your interest in YUVA. The project is at an early stage. Please open an issue before you start a larger change.

## Setup

You need Python 3.12 or newer.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
```

## Tests and checks

CI runs these commands on Ubuntu and macOS. Run them before you open a pull request.

| Command | What it checks |
|---|---|
| `ruff check .` | Common mistakes in the code |
| `ruff format --check .` | Code format |
| `mypy` | Type hints in strict mode |
| `pytest` | The tests in `tests/`. Tests on real logs are skipped if `data/` is empty |
| `python scripts/check_style.py` | The writing rules below |
| `python scripts/check_sdist.py` | The source package holds only files that git tracks. This command needs a network connection |

If you change the reader, also compare it with pyulog on real logs:

```bash
python scripts/download_logs.py
python scripts/crosscheck.py
```

The download has 405 MB.

## Pull requests

- Keep each pull request small. One step is one pull request.
- Write tests together with the code.
- Fill in every field of the pull request template. This includes what did not work.
- Do not add a new dependency without asking first.
- Write the code yourself. Do not copy code from other projects.
- Do not add flight logs that belong to other people. [docs/DATA.md](docs/DATA.md) explains the data rules.

## Writing rules

These rules apply to all text in this repo. This includes the README, docs, code comments, docstrings, error messages, commit messages and pull requests.

The style check reports these as errors:

- The em dash (U+2014) or the en dash (U+2013).
- A comma before "and".
- A line that holds only `---`.
- An emoji.
- One of these words or a form of it: `seamless`, `robust`, `cutting-edge`, `leverage`, `powerful`, `comprehensive`, `delve`, `unleash`, `game-changer`, `holistic`, `meticulous`, `streamline`.

The style check lists sentences with more than 25 words as warnings.

The style check cannot test these rules. Please check them yourself:

- Write like a person. Do not use marketing language.
- Keep sentences short. One idea per sentence. Aim for 20 words or fewer.
- Use English at B2 to C1 level. Explain a technical term the first time it appears.
- Be honest. Do not hide failures or limits.
- Only write numbers that were measured. If a value is not measured yet, write "not measured yet".

The style check reads all Markdown files that git tracks. In Python files it reads only comments, docstrings and other texts that stand alone. An example is the text below a field. It skips code blocks and inline code in Markdown files. It cannot see commit messages, pull requests or error messages, so check those by hand.
