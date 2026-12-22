# Data sources

This file lists the documents and flight logs that YUVA uses or plans to use. The status column shows which ones are in use. The license information was checked on 22 December 2026.

## Documents

| Source | Use | License | Status |
|---|---|---|---|
| [PX4 documentation](https://docs.px4.io/main/en/) | Specification of the ULog format | [CC BY 4.0](https://docs.px4.io/main/en/contribute/licenses.html) | in use |
| [ArduPilot wiki](https://ardupilot.org/dev/) | Description of the DataFlash log format | [CC BY-SA 3.0](https://github.com/ArduPilot/ardupilot_wiki/blob/master/LICENSE) | planned |

We cite these documents. We do not copy their text or tables into this repo.

## Flight logs

| Source | Use | License | In this repo | Status |
|---|---|---|---|---|
| [PX4 Flight Review](https://logs.px4.io) public logs | Tests of the reader. False alarm rate on healthy flights | CC-BY | No. The logs contain flight locations of other people. [crosscheck_logs.txt](crosscheck_logs.txt) lists only log IDs, SHA-256 sums, sizes, versions and vehicle types | in use for the tests of the reader |
| [RflyMAD](https://rfly-openha.github.io/documents/4_resources/dataset.html) by Beihang University | Evaluation on flights with known faults | Copyright by the Reliable Flight Control Group. Non-commercial use only | No. The license does not fit this repo | planned |
| Our own small test files in `tests/fixtures/ulog/` | Tests of the reader | Same license as this repo | Yes | in use |
| Our own synthetic flights | Tests and examples | Same license as this repo | Small files only | planned |
| Our own simulator logs from PX4 and ArduPilot | Tests and examples | Same license as this repo | Small files only | planned |

## Rules

- Never commit flight logs that belong to other people.
- Keep downloaded logs in the `data/` folder. Git ignores it.
- Our own small test logs go into `tests/fixtures/`. Git does not block any log there, so check each new file by hand.
- Credit each source when we publish results that use it.

RflyMAD asks users to cite its paper:

- Title: "RflyMAD: A dataset for multicopter fault detection and health assessment"
- Authors: Le et al.
- Journal: The International Journal of Robotics Research
- Year: 2025
- DOI: [10.1177/02783649241305153](https://doi.org/10.1177/02783649241305153)
