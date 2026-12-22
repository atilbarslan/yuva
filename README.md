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

**Status:** early development. YUVA can read PX4 logs in the ULog format. The reader is tested only with small files that we made. It is not tested on real flight logs yet. YUVA cannot find faults yet.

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

| Feature | Status | Autopilot | Log format |
|---|---|---|---|
| Read logged topics into NumPy arrays | Works. Tested only with small files that we made | PX4 | ULog |
| Read logs with data that was appended after a crash | Works. Tested only with small files that we made | PX4 | ULog |
| Read parameters, information, text messages and dropouts | Works. Tested only with small files that we made | PX4 | ULog |
| Read damaged or unfinished logs as far as possible | Works. Tested only with small files that we made or damaged on purpose | PX4 | ULog |
| `yuva info` shows what a log contains | Works. Tested only with small files that we made | PX4 | ULog |
| Compare the reader with pyulog on real logs | Planned for M1 | PX4 | ULog |
| Find faults | Planned for M3 | PX4 | ULog |
| Read ArduPilot logs | Planned for M4 | ArduPilot | DataFlash |

A topic is a named stream of messages, such as `sensor_accel`. If a drone has two sensors of the same type, each one has its own number. ULog calls this number `multi_id`.

```python
from yuva.ulog import TopicKey, read_ulog

log = read_ulog("flight.ulg")
for key, records in log.topics.items():
    print(key.name, key.multi_id, len(records))

accel = log.topics[TopicKey("sensor_accel", 0)]
print(accel["timestamp"], accel["x"])
print(log.parameters, log.texts, log.warnings)
```

## 5. What it cannot do

Not written yet. This section will be filled in at milestone M3.

## 6. What it could do in the future

Not written yet. This section will be filled in at milestone M6.

## 7. Step by step user guide

Only the `yuva info` command exists so far. The rest of this guide will be written at milestone M6.

### Show what a log contains

1. Get the source code and open its folder:

   ```bash
   git clone https://github.com/atilbarslan/yuva.git
   cd yuva
   ```

2. Install YUVA. You need Python 3.12 or newer:

   ```bash
   python3.12 -m venv .venv
   source .venv/bin/activate
   python -m pip install .
   ```

3. Run the command with the path of a PX4 log. The file name ends with `.ulg`. This example uses a small test file from the repo:

   ```bash
   yuva info tests/fixtures/ulog/full.ulg
   ```

4. Read the result:

   ```text
   PX4 version:  v1.14.3 (release), git 7f65e01
   Logged time:  2.5 s (0 min 2 s)
   Parameters:   2
   Dropouts:     2, 25 ms in total

   Topics:       2
     name     multi_id  samples  rate (Hz)
     battery         0        1    unknown
     cpu             0        3        0.8

   Warnings:     0
   ```

| Line | Meaning |
|---|---|
| PX4 version | The version number and the git hash of the PX4 software. It is "unknown" if the log does not contain it |
| Logged time | The time from the start of logging to the last record. Logging can start before takeoff, so this can be longer than the flight |
| Parameters | The number of settings that the log stores at its start |
| Dropouts | How often the drone could not write its log fast enough. The second number is the total duration of the lost data |
| Topics | The recorded data. The rate is the mean number of records per second between the first and the last record |
| Warnings | Problems in the file. The reader skipped or changed something at this place |

The command returns the exit code 0 if it can read the file. This is also true if there are warnings. It returns 1 if the file is missing or is not a ULog file that YUVA can read.

## 8. How it works

### ULog reader

ULog is a binary format. The file describes its own content, so a reader does not need a fixed list of topics. We wrote the reader from the [official specification](https://docs.px4.io/main/en/dev_log/ulog_file_format.html). We did not read the source code of other readers.

The reader works in these steps:

1. It reads the header and the flag bits. The flag bits tell the reader if it can understand the file.
2. It goes through the file from message to message. Each message starts with its size and its type. The reader checks each message before it uses it.
3. It collects the format messages. A format lists the fields of a topic and their types.
4. It collects the logged bytes of each subscription. A subscription connects a topic to a short number, the `msg_id`.
5. It turns the format of each topic into a NumPy data type. At the end, NumPy reads all bytes of a topic in one step.
6. It checks the time order. If records are out of order, it sorts them by time.

| Section of the specification | Where in the code |
|---|---|
| Data types | `BASIC_TYPES` in `src/yuva/ulog/formats.py` |
| Header Section | `_read_header` in `src/yuva/ulog/reader.py` |
| Definition & Data Section Message Header | `_read_part` in `src/yuva/ulog/reader.py` |
| 'B': Flag Bits Message | `_read_flag_bits` and `read` in `src/yuva/ulog/reader.py` |
| 'F': Format Message | `parse_format` and `build_layouts` in `src/yuva/ulog/formats.py` |
| 'A': Subscription Message | `parse_subscription` in `src/yuva/ulog/messages.py`. `_parse_new_topic` in `src/yuva/ulog/reader.py` |
| 'D': Logged Data Message | `_read_part` and `_records` in `src/yuva/ulog/reader.py` |
| 'I', 'M', 'P', 'Q', 'L', 'C', 'S', 'O' and 'R' messages | One function each in `src/yuva/ulog/messages.py` |
| Requirements for Parsers | `_read_other`, `_leads_to_message` and `_find_sync` in `src/yuva/ulog/reader.py` |

Some details of the result:

- Each topic is one structured array. A field is read with its name, for example `records["x"]`.
- A nested format is a record inside a record. An array of 3 values has 3 columns.
- Padding fields are not shown. They only fill space between other fields.
- A `char` array is a byte string. Zero bytes at its end are not shown.
- A topic with a subscription but without data is an empty array.
- The arrays are read only.
- Parameters from the start of the log are in `log.parameters`. Later changes are in `log.changed_parameters`.
- Split information entries are joined into one value.

### Damaged files

A log can be damaged or can end too early, for example after a crash. PX4 can write synchronization messages for this case. They have a fixed content, so a reader can search for them.

| Problem in the file | What the reader does |
|---|---|
| A message has an unknown type or wrong content. Good messages follow it | It skips this message |
| A message has a wrong size. The reader loses its place in the file | It continues at the next synchronization message |
| The reader loses its place and there is no later synchronization message | It keeps all data before this place and skips the rest |
| The file ends inside a message | It drops this message |
| The format version is unknown | It reads the file |
| The log uses unknown features that change the format. The flag bits show this | It refuses the file with an error |

In all cases except the last one, `log.warnings` tells what was skipped and where. Equal warnings are counted and shown once.

## 9. Validation and results

Not written yet. This section will be filled in at milestone M3.

## 10. Technical requirements

| Topic | Requirement |
|---|---|
| Python | 3.12 or newer. CI tests only 3.12 |
| Operating system | CI tests Ubuntu and macOS. Windows is not tested yet |
| Memory | The reader loads the whole file into memory. The exact need is not measured yet |
| Speed and log size limits | Not measured yet |

This library is installed with the package.

| Library | Use | License |
|---|---|---|
| [NumPy](https://pypi.org/project/numpy/) 2 or newer | Arrays for the logged data | BSD-3-Clause. Some bundled parts use 0BSD, MIT, Zlib or CC0-1.0 |

These tools are used for development. They are not installed with the package.

| Tool | Use | License |
|---|---|---|
| [pytest](https://pypi.org/project/pytest/) | Runs the tests | MIT |
| [hypothesis](https://pypi.org/project/hypothesis/) | Creates random input for the tests | MPL-2.0 |
| [ruff](https://pypi.org/project/ruff/) | Checks code style and format | MIT |
| [mypy](https://pypi.org/project/mypy/) | Checks type hints | MIT |
| [hatchling](https://pypi.org/project/hatchling/) | Builds the package | MIT |

## 11. Development log

Each step was checked by an independent review before the lead merged it.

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

### M1: ULog reader

**Step 1: core reader** ([pull request 3](https://github.com/atilbarslan/yuva/pull/3))

Done: header, flag bits, appended data, formats, subscriptions and logged data. The tests use small files that we built byte by byte.

| Problem | Solution |
|---|---|
| A log can stop in the middle of a message before appended data starts. The size in that message then points into the new data | The reader treats each part of the file on its own. It drops the unfinished message at the end of a part |
| A format can use another format that is defined later | The reader builds the data types after it has read the whole file |
| A writer may leave out the padding at the end of a message | The reader accepts the shorter message and fills the gap with zeros. Padding inside a nested format must be there |
| A damaged file could describe a huge or very deep format | A format can have at most 65535 bytes, because a message cannot be larger. It can have at most 100 levels. The specification has no limit for levels |
| The helper that builds test files could have the same error as the reader | One test uses bytes that we wrote by hand. We also read the three test files with pyulog by hand. All values were the same. This check is not part of the test suite. Step 3 will turn it into a test |

**Step 2: other messages, damaged files and the first command** ([pull request 4](https://github.com/atilbarslan/yuva/pull/4))

Done: all message types of the specification, recovery after damage, warnings and the `yuva info` command. Tests with random damage use hypothesis.

| Problem | Solution |
|---|---|
| A message with an unknown type can be a new feature or a sign of damage. The specification does not say how to tell them apart | The reader looks at the messages behind it. If a good message follows, it skips only the unknown one. If not, it searches for the next synchronization message |
| Failed: the first version missed a synchronization message if a wrong size ended inside it. A test with random damage found this. One changed byte hid all later data | The search now also covers a synchronization message that starts inside the current message |
| Failed: the second version still missed it if the wrong size ended exactly at the start of another message. The same test found this | The reader now searches inside every message that is not plain data |
| A log with many unknown messages could make the reader check the same messages again and again | It remembers up to which place it has already checked. A test with 200,000 unknown messages covers this |
| A text entry can be split in the middle of a character | The reader joins the bytes first and then turns them into text |
| Parameter changes have no time in ULog | The reader keeps only their order. See section 13 |

## 12. Decisions and trade-offs

These decisions were made in M0 and M1. Later milestones will add more.

| Decision | Reason | Trade-off |
|---|---|---|
| License: BSD-3-Clause | It allows commercial use. PX4 and pyulog use the same type of license | Others may use the code in closed products |
| Language: Python 3.12 | The analysis needs signal processing. Examples are filters and the FFT, which shows the frequencies in a signal. NumPy and SciPy already provide these tools, so we do not have to write them. They will be added when the analysis needs them. Python also lets our tests compare our reader directly with pyulog | Python can be slow on large files. The speed is not measured yet |
| Fault detection with rules and physics, not machine learning | Each alarm has a physical reason that a user can check. No training data is needed | Each fault type needs its own rule. A fault without a rule will not be found |
| `pyproject.toml` names the folders that go into the source package | A private local file cannot enter the package from the top folder | A new top folder must be added to the list by hand |
| Our own ULog reader, written from the specification | We control how it handles damaged files. We can test it against pyulog as an independent reader | More work than using pyulog |
| NumPy is the first runtime dependency | It stores large arrays and reads binary data quickly | The package is larger |
| pyulog and hypothesis are only for development. hypothesis was added in step 2 of M1. pyulog will follow in step 3 | Users do not have to install them | None known |
| The reader loads the whole file into memory | The code is simpler | A very large log needs a lot of memory |
| The reader sorts the records of a topic by time | The analysis can rely on the order | The original order in the file is lost |
| The reader skips a message that breaks the specification and adds a warning. In step 1 it stopped with an error | The rest of a damaged log is still useful, for example after a crash | Users must read the warnings. Some data can be missing |
| The reader refuses a file with circular formats, even if it could read the rest | The specification forbids them | None known |
| The reader will be compared with pyulog on 30 public logs from at least 5 PX4 versions. Each file has at most 50 MB | Real logs show problems that our own files do not | Not done yet |
| The reader may take at most 2 times as long as pyulog on these logs | It stays usable on real logs | Not measured yet |

## 13. Known issues

These problems are open now.

| Issue | What to do for now |
|---|---|
| The reader is not tested on real flight logs yet | Do not rely on its results |
| The reader cannot find every damage. A wrong value inside a message of the right size looks like good data | Be careful with logs that show warnings |
| After damage, all data up to the next synchronization message is lost. Without such a message, the rest of the file is lost | Read the warnings. They show how many bytes were skipped |
| ULog stores no time for parameter changes and dropouts. The reader gives only their order | None |
| `tests/fixtures/` accepts every type of log. A log that belongs to another person could be added by mistake | Reviewers check each new file in that folder |
| The style check cannot see commit messages, pull requests or error messages | Check these texts by hand |
| A file that git does not track can still enter a local build if it is in `src/yuva/`, `tests/` or `scripts/` | Run `python scripts/check_sdist.py` before you share a package. It reports such files |
| Windows is not tested | Use macOS or Linux |

## 14. Data sources and credits

The reader uses the ULog specification in the PX4 documentation. No flight data from other people is used yet. [docs/DATA.md](docs/DATA.md) lists all sources with their licenses and the rules for using them.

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
| `src/yuva/ulog/` | The ULog reader |
| `tests/` | The tests |
| `tests/ulog_builder.py` | Builds the small ULog files in `tests/fixtures/ulog/` |
| `scripts/check_style.py` | Checks the writing style of all text |
| `scripts/check_sdist.py` | Checks which files go into the source package |
| `docs/DATA.md` | Planned data sources and their licenses |
| `.github/` | CI workflow and pull request template |

## 17. License and citation

YUVA uses the BSD-3-Clause license. The full text is in [LICENSE](LICENSE).

Citation details are not written yet. They will be added at milestone M6.
