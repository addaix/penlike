# About this build

This documentation was built on **2026-12-23 02:52 UTC** from commit 9ecbd16 on branch main, for **penlike 0.0.10** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.10) is behind the latest release on PyPI (0.0.11): `pip install penlike` gives newer code than these docs describe.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 9ecbd16d6942c35726a74eb5a939bedce414348c |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/penlike        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/penlike                                                                |
| Run          | 51231908794                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 9ecbd16d6942c35726a74eb5a939bedce414348c (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.26  |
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

Latest release: 0.0.11, newer than the documented version (0.0.10).

## Reproduce

```bash
git clone https://github.com/addaix/penlike && cd penlike
git checkout 9ecbd16d6942c35726a74eb5a939bedce414348c
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
