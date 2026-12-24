# About this build

This documentation was built on **2026-12-24 13:37 UTC** from commit 7b1bf99 on branch main, for **penlike 0.0.14** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.14) is behind the latest release on PyPI (0.0.15): `pip install penlike` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 7b1bf9978d01698b0e411a218ef137271e113971 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/penlike        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/penlike                                                                |
| Run          | 51596038226                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 7b1bf9978d01698b0e411a218ef137271e113971 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.32  |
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

Latest release: 0.0.15, newer than the documented version (0.0.14).

## Reproduce

```bash
git clone https://github.com/addaix/penlike && cd penlike
git checkout 7b1bf9978d01698b0e411a218ef137271e113971
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
