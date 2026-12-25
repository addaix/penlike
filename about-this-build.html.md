# About this build

This documentation was built on **2026-12-25 08:10 UTC** from commit b8780d1 on branch main, for **penlike 0.0.18** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | b8780d1763864247dedd36fd3d35efe3293ca593 |
| Branch              | main                                     |
| Tags at this commit | 0.0.18                                   |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/penlike        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/penlike                                                                |
| Run          | 51752583808                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | f13f8219a1381aefab00e213e3b31f9f98e21890 (in the history of the built commit) |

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

Latest release: 0.0.18, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/penlike && cd penlike
git checkout b8780d1763864247dedd36fd3d35efe3293ca593
pip install "epythet==0.2.32"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
