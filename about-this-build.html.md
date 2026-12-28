# About this build

This documentation was built on **2026-12-28 17:00 UTC** from commit 2e425c4 on branch main, for **expertsmith 0.0.2** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                           |
|---------------------|-------------------------------------------|
| Commit              | 2e425c4eb00d80d7e6707f276182244936c6ef1e  |
| Branch              | main                                      |
| Tags at this commit | none                                      |
| Working tree        | clean                                     |
| Remote              | https://github.com/thorwhalen/expertsmith |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/expertsmith                                                        |
| Run          | 52342314849                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 2e425c4eb00d80d7e6707f276182244936c6ef1e (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                                         |
|---------------|-----------------------------------------|
| theme         | auto (Sphinx theme sphinxawesome_theme) |
| accent        | #55499c                                 |
| api_generator | autosummary                             |
| ignore        | tests/, scrap/, examples/               |
| agent_outputs | true                                    |
| aggregates    | md                                      |
| ai_artifacts  | true                                    |

## Package on PyPI

Latest release: 0.0.2, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/expertsmith && cd expertsmith
git checkout 2e425c4eb00d80d7e6707f276182244936c6ef1e
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
