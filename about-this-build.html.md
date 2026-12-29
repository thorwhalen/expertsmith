# About this build

This documentation was built on **2026-12-29 08:47 UTC** from commit 30ff9b1 on branch main, for **expertsmith 0.0.6** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.6) is behind the latest release on PyPI (0.0.7): `pip install expertsmith` gives newer code than these docs describe.

## Source

|                     |                                           |
|---------------------|-------------------------------------------|
| Commit              | 30ff9b12009c0d71b1c1c7d46796be9cdecac97f  |
| Branch              | main                                      |
| Tags at this commit | none                                      |
| Working tree        | clean                                     |
| Remote              | https://github.com/thorwhalen/expertsmith |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/expertsmith                                                        |
| Run          | 52484540920                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 30ff9b12009c0d71b1c1c7d46796be9cdecac97f (in the history of the built commit) |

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

Latest release: 0.0.7, newer than the documented version (0.0.6).

## Reproduce

```bash
git clone https://github.com/thorwhalen/expertsmith && cd expertsmith
git checkout 30ff9b12009c0d71b1c1c7d46796be9cdecac97f
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
