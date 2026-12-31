# About this build

This documentation was built on **2026-12-31 15:00 UTC** from commit 275b7d1 on branch main, for **expertsmith 0.0.7** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.7) is behind the latest release on PyPI (0.0.8): `pip install expertsmith` gives newer code than these docs describe.

## Source

|                     |                                           |
|---------------------|-------------------------------------------|
| Commit              | 275b7d1ff616c957df89a83d0d813d50d45db6c0  |
| Branch              | main                                      |
| Tags at this commit | none                                      |
| Working tree        | clean                                     |
| Remote              | https://github.com/thorwhalen/expertsmith |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/expertsmith                                                        |
| Run          | 52986243717                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 275b7d1ff616c957df89a83d0d813d50d45db6c0 (in the history of the built commit) |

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

Latest release: 0.0.8, newer than the documented version (0.0.7).

## Reproduce

```bash
git clone https://github.com/thorwhalen/expertsmith && cd expertsmith
git checkout 275b7d1ff616c957df89a83d0d813d50d45db6c0
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
