# About this build

This documentation was built on **2026-12-23 13:12 UTC** from commit d7f4030 on branch main, for **penlike 0.0.11** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | d7f4030c479ca6cee0c7d3a2a2bf0ee732fe71fc |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/penlike        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/penlike                                                                |
| Run          | 51340289136                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | d7f4030c479ca6cee0c7d3a2a2bf0ee732fe71fc (in the history of the built commit) |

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

Latest release: 0.0.11, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/penlike && cd penlike
git checkout d7f4030c479ca6cee0c7d3a2a2bf0ee732fe71fc
pip install "epythet==0.2.26"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
