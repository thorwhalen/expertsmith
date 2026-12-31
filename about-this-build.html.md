# About this build

This documentation was built on **2026-12-31 18:21 UTC** from commit cf5da07 on branch main, for **expertsmith 0.0.11** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                           |
|---------------------|-------------------------------------------|
| Commit              | cf5da07f292c6a0277c8c95c3972ea703481a5c7  |
| Branch              | main                                      |
| Tags at this commit | none                                      |
| Working tree        | clean                                     |
| Remote              | https://github.com/thorwhalen/expertsmith |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/expertsmith                                                        |
| Run          | 53015867020                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | cf5da07f292c6a0277c8c95c3972ea703481a5c7 (in the history of the built commit) |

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

Latest release: 0.0.11, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/thorwhalen/expertsmith && cd expertsmith
git checkout cf5da07f292c6a0277c8c95c3972ea703481a5c7
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
