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

**Status:** early development. YUVA can read PX4 logs in the ULog format. We compared the reader with pyulog on 30 real flight logs. All values were equal. YUVA cannot find faults yet.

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

### About the author

I am Atıl Arslan. I studied physics at Middle East Technical University (METU) in Ankara. I graduated with a B.S. degree and an honor certificate in 2015.

From 2018 to 2019, I worked on the Eastern Anatolia Observatory project at METU. I followed the progress of the project and wrote its reports.

My first real work with software was in a course on digital electronics at METU. Most of the work in this course was programming. I also helped other students in the class with their code. The professor of the luminescence laboratory noticed my results and my discipline in this course. In 2019, the professor asked me to join the lab as an unpaid research assistant. I built control units for the devices of the lab. The electronic design, the mechanical design, the experiments, the software and the reports were all my work. The software ran on Arduino and Python.

From 2021 to 2023, I studied cybersecurity and earned certificates. In 2022, I did a penetration testing internship at a security company in Istanbul. I finished it with the highest score of all interns.

In 2023, I trained as a UAV pilot at a UAV manufacturer in Türkiye and finished first in my class. After the training, I flew MALE-class drones there. Before I left, I also worked as an instructor pilot.

In 2026, I built [Shuttle & Valet Ops](https://github.com/atilbarslan/shuttle-valet-ops) on my own. It is a B2B software product for shuttle and valet route management.

This background is the reason for YUVA. As a pilot, I saw how a fault looks from the ground. As a physicist, I want a measured value behind every diagnosis.

## 4. What it can do today

| Feature | Status | Autopilot | Log format |
|---|---|---|---|
| Read logged topics into NumPy arrays | Works. Equal to pyulog on 30 real logs | PX4 | ULog |
| Read logs with data that was appended after a crash | Works. Equal to pyulog on 2 real logs with such data | PX4 | ULog |
| Read parameters, information, text messages and dropouts | Works. Equal to pyulog on 30 real logs | PX4 | ULog |
| Read damaged or unfinished logs as far as possible | Works. Tested with small files that we damaged on purpose. One of the 30 real logs is damaged too | PX4 | ULog |
| `yuva info` shows what a log contains | Works. Its numbers are tested only with small files that we made | PX4 | ULog |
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
| Logged time | The time from the start of logging to the last record. If the log has no records, the last text message counts. Logging can start before takeoff, so this can be longer than the flight |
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
7. It checks the `bool` fields. A byte other than 0 and 1 is set to 1. A warning names the field and the number of values.

A ULog file has two sections. The definitions section ends before the first subscription or text message. This is the rule of the specification. A tagged text message counts as a text message here. The data section follows.

| Message in the data section | What the reader does |
|---|---|
| Parameter (`P`) | It stores the value as a change |
| Default parameter (`Q`) or information (`I`, `M`) | It stores the value as usual. The specification allows these messages here |
| Format (`F`) | It uses the format and adds a warning. The specification does not list this message for the data section |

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
- A `bool` is always stored as 0 or 1.
- Padding fields are not shown. They only fill space between other fields.
- A `char` array is a byte string. Zero bytes at its end are not shown.
- A topic with a subscription but without data is an empty array.
- The arrays are read only.
- Parameters from the start of the log are in `log.parameters`. Later changes are in `log.changed_parameters`.
- ULog stores no time for a parameter change. We give two approximate limits. `not_before` is the time of the last message with a time before the change in the file. `not_after` is the time of the first one after it.
- The real time of a change can be outside of these limits, because the drone can write messages late. A limit is `None` if there is no such message.
- Split information entries are joined into one value.

### Damaged files

A log can be damaged or can end too early, for example after a crash. PX4 can write synchronization messages for this case. They have a fixed content, so a reader can search for them.

| Problem in the file | What the reader does |
|---|---|
| A message has an unknown type or wrong content. Good messages follow it | It skips this message |
| A message has a wrong size. The reader loses its place in the file | It continues at the next synchronization message |
| The reader loses its place and there is no later synchronization message | It keeps all data before this place and skips the rest |
| The file ends inside a message | It drops this message |
| The file contains a block of zero bytes. Good messages or the end of the file follow it | It skips the block in one step |
| The format version is unknown | It reads the file |
| The log uses unknown features that change the format. The flag bits show this | It refuses the file with an error |

In all cases except the last one, `log.warnings` tells what was skipped and where. Equal warnings are counted and shown once.

## 9. Validation and results

Results for fault detection do not exist yet. They will be added at milestone M3.

### ULog reader

We read 30 public flight logs with our reader and with pyulog 1.4.0. pyulog is the ULog reader of the PX4 project. A script compares every value of every field. Two numbers are equal only if all their bits are equal.

| Measurement | Result |
|---|---|
| Logs | 30, together 405 MB |
| PX4 versions | 14 release series, from v1.5 to v1.18 |
| Vehicle types | 14, for example quadrotor, fixed wing, helicopter and ground rover |
| Logs with dropouts, appended data or damage | 9 with dropouts, 2 with appended data, 1 with a damaged part. 2 end inside a message |
| Equal topic fields | 42,238 of 42,238 (100%) |
| Values in these fields | 95,568,694 |
| Other items: information, parameters, text messages and dropouts | 54,457. All are equal |
| Total reading time | 1.76 s with our reader, 3.45 s with pyulog |
| Time ratio, ours to pyulog | 0.51 in total. Single logs are between 0.45 and 0.63. The target was 2 or less |

Each array element counts as one field. The times are the best of three runs for each log. We measured them on a computer with an Apple M4 processor and 16 GB of memory. It used macOS 27.0.1, Python 3.12.13 and NumPy 2.5.5.

These commands repeat the measurement. The first one downloads the logs into `data/` and checks their SHA-256 sums:

```bash
python -m pip install -e ".[dev]"
python scripts/download_logs.py
python scripts/crosscheck.py
```

`pytest -m realdata` runs the same comparison as a test. It skips each log that is not in `data/`. CI has no real logs, so it compares the two readers only on our small test files.

**How the logs were selected.** The rule was written before the first comparison. No log was replaced after it. `python scripts/download_logs.py --select` made this selection. Do not run it again to get other results. The public list grows, so a new selection can be different.

1. The log has a PX4 version from v1.5 to v1.18. It lasts between 1 and 20 minutes and does not come from a simulator.
2. Each of the 14 versions gives one quadrotor and one vehicle of another type. Types that were chosen least often come first.
3. Two more logs have appended data. They come from logs that their owners rated as a crash caused by software or hardware. They can be shorter than 1 minute.
4. No vehicle is used twice. No file is larger than 50 MB.
5. If several logs fit, the lowest SHA-256 sum of the log ID decides.

[docs/crosscheck_logs.txt](docs/crosscheck_logs.txt) lists the selected logs.

**How the logs are downloaded.** The [PX4 documentation](https://docs.px4.io/main/en/dev_log/flight_log_analysis_statistical.html) says that the public logs can be downloaded in bulk. It names a script of the PX4 project for this. We wrote our own script, which uses the same public server. We keep the number of requests small:

- Both modes send one request at a time and at most 10 requests per minute. The download of all 30 logs needs about 3 minutes or more.
- The server forwards each request to its file storage. We count this as one request.
- The normal download gets only the 30 listed logs. A log that is already in `data/` with the right SHA-256 sum is not downloaded again.
- `--select` stops the search for appended data as soon as it has enough logs.

**Different forms of the same content.** The two readers show some content in a different form. The script translates it before it compares the values. The last column shows how often this was needed in the 30 logs.

| Content | pyulog | Our reader | Count |
|---|---|---|---|
| `char` array | One field with numbers for each character | One byte string | 154 characters |
| `bool` field | Number | `bool` | 7,996 fields |
| `bool` byte other than 0 and 1 | Raw byte, for example 70 | Set to 1 | 510 values |
| Padding field | Shown | Hidden | 515 fields |
| Topic without data | Missing | Empty array | 348 topics |
| Array in an information message | Raw bytes | List of numbers | 11 |
| Split information entry | List of parts | One joined value | 125 |
| Level of a text message | ASCII code of the digit | Number from 0 to 7 | 22,618 |
| Time of a parameter change | One approximate time | Two limits | 37 |
| Records out of time order | Order of the file | Sorted by time | 0 |
| Topic that gets a second `msg_id` | Two topics | One topic | 0 |
| Text bytes that are not UTF-8 | Left out | Marked with U+FFFD | 0 |

For a `bool` byte other than 0 and 1, the script checks that our value is 1. All 510 values are in one field, `has_vtol_approach` of the topic `rtl_status`. They come from 7 logs with PX4 v1.15 or newer. We do not know why PX4 writes them.

The last three forms did not appear in the real logs. Only our small test files cover them.

**Time of parameter changes.** The logs have 37 parameter changes. The time from pyulog is inside our two limits for all 37. This does not prove that the time is correct, because both readers estimate it from nearby messages. The limits are between 0.1 ms and 34 ms apart.

Newer PX4 versions also log a topic with the name `parameter_update`. All 14 selected logs from v1.12 or newer have it. None of the 16 older logs have it. It has a time, but it does not contain the name of the parameter. Our reader does not use it to find the time of a change.

**Limits of this check.** It shows that two readers agree. If both understand the specification in the same wrong way, the check cannot find it. There are only two or three logs for each PX4 version.

## 10. Technical requirements

| Topic | Requirement |
|---|---|
| Python | 3.12 or newer. CI tests only 3.12 |
| Operating system | CI tests Ubuntu and macOS. Windows is not tested yet |
| Memory | The reader loads the whole file into memory. The exact need is not measured yet |
| Speed | 405 MB of logs in 1.77 s on an Apple M4 computer. Section 9 has the details |
| Log size limit | Not measured yet. The largest tested log has 40 MB |

This library is installed with the package.

| Library | Use | License |
|---|---|---|
| [NumPy](https://pypi.org/project/numpy/) 2 or newer | Arrays for the logged data | BSD-3-Clause. Some bundled parts use 0BSD, MIT, Zlib or CC0-1.0 |

These tools are used for development. They are not installed with the package.

| Tool | Use | License |
|---|---|---|
| [pytest](https://pypi.org/project/pytest/) | Runs the tests | MIT |
| [hypothesis](https://pypi.org/project/hypothesis/) | Creates random input for the tests | MPL-2.0 |
| [pyulog](https://pypi.org/project/pyulog/) | Second reader for the comparison in section 9 | BSD-3-Clause |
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

Note: the reader has worked in a different way since step 2. It builds the data type of a topic when it reads the subscription. This is possible because all formats come in the definitions section, before the first subscription.

**Step 2: other messages, damaged files and the first command** ([pull request 4](https://github.com/atilbarslan/yuva/pull/4))

Done: all message types of the specification, recovery after damage, warnings and the `yuva info` command. Tests with random damage use hypothesis.

| Problem | Solution |
|---|---|
| A message with an unknown type can be a new feature or a sign of damage. The specification does not say how to tell them apart | The reader looks at the messages behind it. If a good message follows, it skips only the unknown one. If not, it searches for the next synchronization message |
| First attempt: the reader missed a synchronization message if a wrong size ended inside it. A test with random damage found this. One changed byte hid all later data | The search now also covers a synchronization message that starts inside the current message |
| Second attempt: the reader still missed it if the wrong size ended exactly at the start of another message. The same test found this | The reader now searches inside every message that is not plain data |
| A log with many unknown messages could make the reader check the same messages again and again | It remembers up to which place it has already checked. A test with 200,000 unknown messages covers this |
| A text entry can be split in the middle of a character | The reader joins the bytes first and then turns them into text |
| Parameter changes have no time in ULog | The reader keeps only their order. Step 3 added approximate time limits |

**Step 3: comparison with pyulog on real logs** ([pull request 5](https://github.com/atilbarslan/yuva/pull/5))

Done: a download script, a list of 30 public logs, a script that compares both readers and time limits for parameter changes. Section 9 shows the results.

| Problem | Solution |
|---|---|
| One log was read 8.8 times slower than with pyulog. It contains 9 MB of zero bytes. The reader treated every 3 bytes as an unknown message | The reader now skips such a block in one step. The ratio for this log is now 0.62. For all logs it went from 1.30 to 0.51 |
| Two old logs have the format version 0. The specification does not describe it. The reader gave a warning | All values were equal to pyulog, so the reader now accepts version 0 without a warning |
| The two readers show some content in a different form. Real differences could hide behind this | The script counts each form. Tests give the two readers different files and check that the difference is reported |
| Our test file with damage gives a different result in pyulog. We built the file, so we know its content. It has two records that can be read. Our reader finds both. pyulog finds one | This file is not part of the comparison with pyulog. It has its own test |
| Few logs have appended data. The public list does not show which ones | The script reads the first 59 bytes of logs that were rated as a crash. It found 2 in 402 logs |

### M1.1: fixes after an independent audit

([pull request 6](https://github.com/atilbarslan/yuva/pull/6))

After M1, an independent audit checked the code and the documents. The lead decided which findings to fix.

| Finding | Fix |
|---|---|
| `bool` fields in real logs can hold bytes such as 70. The reader kept these bytes | The reader sets them to 1 and adds a warning. The comparison with pyulog counts them |
| The search for appended data asked for all 402 crash logs before it chose two | It stops when it has enough logs. Both modes send at most 10 requests per minute. Before, the normal download sent 4 requests at the same time |
| A download was kept in memory. A failed download could leave a partial file | The script writes in small pieces and deletes the partial file after an error. It also notices a connection that ends too early |
| A wrong file in `data/` was reported but not replaced | The script says so and downloads the file again |
| A format in the data section gave no warning | It gives one now. None of the 30 real logs has this case |
| An information message could have an empty array of any type | Only `char[0]` is accepted. 29 of the 30 real logs use it. No other empty array appears in them |
| A zero before a used offset of appended data gave no warning | It gives one now |
| `yuva info` showed no time for a log with only text messages. It could also read a `bool` as a version number | Both are fixed |
| The output of `scripts/crosscheck.py` cut the version text after 24 characters | It shows the full text |
| The style check did not read the texts below fields and variables. A docstring could hide a comment on the same line | It reads all of them. This found no new errors in our text |
| The style check stopped with a Python error outside of a git repo | It shows a clear message |
| The log entry about data types in step 1 was out of date | It has a note now |

We did not agree with one finding. It said that the definitions section ends at the wrong place and that `Q` messages in the data section need a warning. The specification says that the section ends before the first subscription or text message. It also lists `Q` as a message of the data section. We kept this behavior and described it in section 8.

## 12. Decisions and trade-offs

These decisions were made in M0 and M1. Later milestones will add more.

| Decision | Reason | Trade-off |
|---|---|---|
| License: BSD-3-Clause | It allows commercial use. PX4 and pyulog use the same type of license | Others may use the code in closed products |
| Language: Python 3.12 | The analysis needs signal processing. Examples are filters and the FFT, which shows the frequencies in a signal. NumPy and SciPy already provide these tools, so we do not have to write them. They will be added when the analysis needs them. Python also lets our tests compare our reader directly with pyulog | Python can be slow on large files. Section 9 shows the speed of the reader |
| Fault detection with rules and physics, not machine learning | Each alarm has a physical reason that a user can check. No training data is needed | Each fault type needs its own rule. A fault without a rule will not be found |
| `pyproject.toml` names the folders that go into the source package | A private local file cannot enter the package from the top folder | A new top folder must be added to the list by hand |
| Our own ULog reader, written from the specification | We control how it handles damaged files. We can test it against pyulog as an independent reader | More work than using pyulog |
| NumPy is the first runtime dependency | It stores large arrays and reads binary data quickly | The package is larger |
| NumPy must be version 2 or newer | We test only with NumPy 2. We did not check if older versions work | Users with NumPy 1 must update it |
| The reader sets `bool` bytes other than 0 and 1 to 1 and adds a warning | The analysis can rely on 0 and 1. The value stays true | The original byte is lost |
| pyulog and hypothesis are only for development | Users do not have to install them | None known |
| The reader loads the whole file into memory | The code is simpler | A very large log needs a lot of memory |
| The reader sorts the records of a topic by time | The analysis can rely on the order | The original order in the file is lost |
| The reader skips a message that breaks the specification and adds a warning. In step 1 it stopped with an error | The rest of a damaged log is still useful, for example after a crash | Users must read the warnings. Some data can be missing |
| The reader refuses a file with circular formats, even if it could read the rest | The specification forbids them | None known |
| The reader is compared with pyulog on 30 public logs from at least 5 PX4 versions. Each file has at most 50 MB | Real logs show problems that our own files do not | The logs are not in the repo, so CI cannot run this comparison |
| Parameter changes get two approximate time limits | The analysis needs to know if a change came before or after a fault | The limits can be wrong if the drone wrote messages late |
| The reader may take at most 2 times as long as pyulog on these logs | It stays usable on real logs | None known. The measured ratio is 0.51 |

## 13. Known issues

These problems are open now.

| Issue | What to do for now |
|---|---|
| The reader is tested on 30 real logs, but only on two or three for each PX4 version | Compare important results with a second tool |
| The reader cannot find every damage. A wrong value inside a message of the right size looks like good data | Be careful with logs that show warnings |
| After damage, all data up to the next synchronization message is lost. Without such a message, the rest of the file is lost | Read the warnings. They show how many bytes were skipped |
| Real logs can hold `bool` bytes other than 0 and 1. This is solved: the reader sets them to 1. We do not know why PX4 writes them | Read the warnings. They name the field. Its content may have no meaning in this log |
| The reader loads the whole file into memory. The largest file that works is not measured yet | Be careful with logs that are much larger than 40 MB |
| A [post in the PX4 forum](https://discuss.px4.io/t/49391) says that the script of the PX4 project sends at most 10 requests per minute. Our script has the same limit. The `robots.txt` file of the server also asks automatic programs not to read the site | Download only the listed logs. Do not run `--select` again without a reason |
| ULog stores no time for parameter changes. The limits `not_before` and `not_after` are approximate | Do not use them as exact times |
| ULog stores no time for dropouts. The reader gives only their order and duration | None |
| `tests/fixtures/` accepts every type of log. A log that belongs to another person could be added by mistake | Reviewers check each new file in that folder |
| The style check cannot see commit messages, pull requests or error messages | Check these texts by hand |
| A file that git does not track can still enter a local build if it is in `src/yuva/`, `tests/`, `scripts/` or `docs/` | Run `python scripts/check_sdist.py` before you share a package. It reports such files |
| Windows is not tested | Use macOS or Linux |

## 14. Data sources and credits

The reader uses the ULog specification in the PX4 documentation. The comparison in section 9 uses 30 public logs from PX4 Flight Review. We thank the pilots who shared them. The logs are not part of this repo. [docs/DATA.md](docs/DATA.md) lists all sources with their licenses and the rules for using them.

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
| `scripts/download_logs.py` | Selects and downloads the public logs for the comparison |
| `scripts/crosscheck.py` | Compares our reader with pyulog and measures the speed |
| `docs/DATA.md` | Data sources and their licenses |
| `docs/crosscheck_logs.txt` | The public logs for the comparison with their SHA-256 sums |
| `.github/` | CI workflow and pull request template |

## 17. License and citation

YUVA uses the BSD-3-Clause license. The full text is in [LICENSE](LICENSE).

Citation details are not written yet. They will be added at milestone M6.
