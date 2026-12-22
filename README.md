# YUVA

[![CI](https://github.com/atilbarslan/yuva/actions/workflows/ci.yml/badge.svg)](https://github.com/atilbarslan/yuva/actions/workflows/ci.yml)

**Contents**

1. [Title and summary](#1-title-and-summary)
2. [Quick start](#2-quick-start)
3. [Why this project](#3-why-this-project)
4. [What it can do today](#4-what-it-can-do-today)
5. [What it cannot do](#5-what-it-cannot-do)
6. [What it could do in the future](#6-what-it-could-do-in-the-future)
7. [Step by step user guide](#7-step-by-step-user-guide)
8. [How it works](#8-how-it-works)
9. [Validation and results](#9-validation-and-results)
10. [Technical requirements](#10-technical-requirements)
11. [Development log](#11-development-log)
12. [Decisions and trade-offs](#12-decisions-and-trade-offs)
13. [Known issues](#13-known-issues)
14. [Data sources and credits](#14-data-sources-and-credits)
15. [How this was built](#15-how-this-was-built)
16. [Contributing, tests and project structure](#16-contributing-tests-and-project-structure)
17. [License and citation](#17-license-and-citation)

## 1. Title and summary

YUVA is a tool that will read drone flight logs and find faults in them. The goal is to report what failed, when it failed and how large the fault was. It is planned for two autopilots, PX4 and ArduPilot. An autopilot is the software that flies the drone.

In Turkish, "yuva" means nest and home.

**Status:** early development. YUVA cannot read a log yet. The package only has a `yuva --version` command.

The work is split into milestones. The sections below refer to them by number.

| Milestone | Content |
|---|---|
| M0 | Package, CI and documents |
| M1 | Reader for ULog, the log format of PX4 |
| M2 | Synthetic flights with known faults |
| M3 | First fault analysis and its evaluation |
| M4 | Reader for DataFlash, the log format of ArduPilot. Tests with the simulators of both autopilots |
| M5 | Validation on real flights |
| M6 | Reports, web interface and first release |
| M7 | Optional extensions |

## 2. Quick start

Not written yet. This section will be filled in at milestone M6.

## 3. Why this project

A drone records its sensors, motors and battery during a flight. After a problem, someone has to read this log and find the cause. Good tools exist for plotting the data. In most cases, an experienced person still has to answer the main question: what is broken?

YUVA aims to answer that question itself. It will name the fault, its time and a physical value. Examples are the motor number, the vibration frequency or the battery resistance. It will also show the rule and the measured value behind each decision.

A diagnosis can be wrong. For this reason, YUVA will be tested on flights with known faults. This README will show how often the diagnosis was correct.

| Existing tool | What it does | How YUVA differs |
|---|---|---|
| [PX4 Flight Review](https://logs.px4.io) | Shows a PX4 log as an online report with plots | The user interprets the plots. YUVA aims to name the fault |
| [PlotJuggler](https://github.com/facontidavide/PlotJuggler) | Plots time series data from many sources | It is a general plotting tool. It does not look for drone faults |
| [pyulog](https://github.com/PX4/pyulog) | Reads ULog files in Python and converts them | It reads data and does not analyze it. YUVA will use it only to test its own reader |
| [ArduPilot UAV Log Viewer](https://github.com/ArduPilot/UAVLogViewer) | Shows ArduPilot logs in the browser | The user interprets the plots |
| [ArduPilot WebTools](https://github.com/ArduPilot/WebTools) | Analyzes single topics such as filters, PID control or the compass | Each tool covers one topic for ArduPilot. YUVA aims to cover general faults for both autopilots |

## 4. What it can do today

Not written yet. This section will be filled in at milestone M1.

## 5. What it cannot do

Not written yet. This section will be filled in at milestone M3.

## 6. What it could do in the future

Not written yet. This section will be filled in at milestone M6.

## 7. Step by step user guide

Not written yet. This section will be filled in at milestone M6.

## 8. How it works

Not written yet. This section will be filled in at milestone M1.

## 9. Validation and results

Not written yet. This section will be filled in at milestone M3.

## 10. Technical requirements

| Topic | Requirement |
|---|---|
| Python | 3.12 or newer. CI tests only 3.12 |
| Operating system | CI tests Ubuntu and macOS. Windows is not tested yet |
| Runtime dependencies | None |
| Memory, speed and log size limits | Not measured yet |

These tools are used for development. They are not installed with the package.

| Tool | Use | License |
|---|---|---|
| [pytest](https://pypi.org/project/pytest/) | Runs the tests | MIT |
| [ruff](https://pypi.org/project/ruff/) | Checks code style and format | MIT |
| [mypy](https://pypi.org/project/mypy/) | Checks type hints | MIT |
| [hatchling](https://pypi.org/project/hatchling/) | Builds the package | MIT |

## 11. Development log

### M0: package, CI and documents

**Step 1: package skeleton and CI** ([pull request 1](https://github.com/atilbarslan/yuva/pull/1))

Done: the `yuva` package, the `--version` option, the first tests, the settings for the development tools and CI on two systems.

| Problem | Solution |
|---|---|
| The source package included a local file that git does not track. Hatchling reads `.gitignore` but not the local exclude list of git | `pyproject.toml` now names the folders that go into the package. Step 2 added a check for this |
| ArduPilot logs often have upper case names such as `00000001.BIN`. The rule `*.bin` misses them on Linux | The rules in `.gitignore` match both cases |
| A new release of ruff or mypy could break CI without a change in our code | The development tools are limited to one release series each |
| The first version test compared the output with a fixed version number. It would fail at the next version change | The review found this. The test now uses the version of the package |
| `.gitignore` blocks flight logs, but our own test logs must be allowed. The exception for `tests/fixtures/` allows every file in that folder | Partly solved. Step 2 blocks `.DS_Store` files there again. A log from another person could still be added by mistake. Reviewers must check new files in that folder |

**Step 2: README, style check and documents** ([pull request 2](https://github.com/atilbarslan/yuva/pull/2))

Done: this README, `CONTRIBUTING.md`, `docs/DATA.md`, a check for the writing style and a check for the source package.

| Problem | Solution |
|---|---|
| CI starts from a clean checkout. It has no private local files, so a simple package check could never fail there | The check also builds a copy of the repo with extra untracked files in it. With the old settings the check fails. With the new settings it passes |
| The package check needs the build backend, which is not a development tool in this project | The script reads the backend from `pyproject.toml` and installs it into a temporary folder. It needs a network connection, so it is a CI step and not a pytest test |
| `CONTRIBUTING.md` must list the banned words, but the style check does not allow them | The words are written as inline code. The style check skips code |
| A comma and the word after it can be on two lines. A search line by line misses this | The style check searches the whole text. A blank line ends the search |
| The review found four sections that were empty although their content was ready | Sections 12, 13, 14 and 17 are filled now |
| The pull request template mixed open questions with decisions | The template now records only decisions |
| Our own text had one sentence with 26 words | The style check listed it as a warning. We split it into a list |

Still open: the style check cannot see commit messages, pull requests or error messages. These need a check by hand.

## 12. Decisions and trade-offs

These decisions were made in M0. Later milestones will add more.

| Decision | Reason | Trade-off |
|---|---|---|
| License: BSD-3-Clause | It allows commercial use. PX4 and pyulog use the same type of license | Others may use the code in closed products |
| Language: Python 3.12 | The analysis needs signal processing. Examples are filters and the FFT, which shows the frequencies in a signal. NumPy and SciPy already provide these tools, so we do not have to write them. They will be added when the analysis needs them. Python also lets our tests compare our reader directly with pyulog | Python can be slow on large files. The speed is not measured yet |
| Fault detection with rules and physics, not machine learning | Each alarm has a physical reason that a user can check. No training data is needed | Each fault type needs its own rule. A fault without a rule will not be found |
| `pyproject.toml` names the folders that go into the source package | A private local file cannot enter the package from the top folder | A new top folder must be added to the list by hand |

## 13. Known issues

These problems are open at the end of M0.

| Issue | What to do for now |
|---|---|
| `tests/fixtures/` accepts every type of log. A log that belongs to another person could be added by mistake | Reviewers check each new file in that folder |
| The style check cannot see commit messages, pull requests or error messages | Check these texts by hand |
| A file that git does not track can still enter a local build if it is in `src/yuva/`, `tests/` or `scripts/` | Run `python scripts/check_sdist.py` before you share a package. It reports such files |
| Windows is not tested | Use macOS or Linux |

## 14. Data sources and credits

No external data is used yet. [docs/DATA.md](docs/DATA.md) lists the planned sources with their licenses and the rules for using them.

| Source | Credit | License |
|---|---|---|
| [PX4 documentation](https://docs.px4.io/main/en/) | PX4 project | CC BY 4.0 |
| [ArduPilot wiki](https://ardupilot.org/dev/) | ArduPilot Dev Team | CC BY-SA 3.0 |
| [PX4 Flight Review](https://logs.px4.io) public logs | PX4 project and the pilots who shared their logs | CC-BY |
| [RflyMAD](https://doi.org/10.1177/02783649241305153) dataset | Le et al. (2025), Reliable Flight Control Group, Beihang University | Non-commercial use only |

## 15. How this was built

Not written yet. This section will be filled in at milestone M6.

## 16. Contributing, tests and project structure

[CONTRIBUTING.md](CONTRIBUTING.md) explains the setup, the checks and the writing rules. To run the tests, install the development tools first:

```bash
python -m pip install -e ".[dev]"
pytest
```

| Path | Content |
|---|---|
| `src/yuva/` | The package |
| `tests/` | The tests |
| `scripts/check_style.py` | Checks the writing style of all text |
| `scripts/check_sdist.py` | Checks which files go into the source package |
| `docs/DATA.md` | Planned data sources and their licenses |
| `.github/` | CI workflow and pull request template |

## 17. License and citation

YUVA uses the BSD-3-Clause license. The full text is in [LICENSE](LICENSE).

Citation details are not written yet. They will be added at milestone M6.
