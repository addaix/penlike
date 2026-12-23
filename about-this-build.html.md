# About this build

This documentation was built on **2026-12-23 15:56 UTC** from commit 90fea5b on branch main, for **penlike 0.0.14** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.14) is ahead of the latest release on PyPI (0.0.13): these docs describe unreleased code.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 90fea5b85bf8af741ed7820eb2943017916457eb |
| Branch              | main                                     |
| Tags at this commit | 0.0.14                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/penlike        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/penlike                                                                |
| Run          | 51374421667                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 0ee3fe19a8c98c0231b9e91726de5891bcb232a0 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.28  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #814a00                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.13, older than the documented version (0.0.14).

## Reproduce

```bash
git clone https://github.com/addaix/penlike && cd penlike
git checkout 90fea5b85bf8af741ed7820eb2943017916457eb
pip install "epythet==0.2.28"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
