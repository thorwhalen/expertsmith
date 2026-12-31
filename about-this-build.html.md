# About this build

This documentation was built on **2026-12-31 17:54 UTC** from commit babe31a on branch main, for **expertsmith 0.0.10** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.10) is behind the latest release on PyPI (0.0.11): `pip install expertsmith` gives newer code than these docs describe.

## Source

|                     |                                           |
|---------------------|-------------------------------------------|
| Commit              | babe31ad3b08a727f2b8e085e84b154ab0e370f0  |
| Branch              | main                                      |
| Tags at this commit | none                                      |
| Working tree        | clean                                     |
| Remote              | https://github.com/thorwhalen/expertsmith |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/expertsmith                                                        |
| Run          | 53011970662                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | babe31ad3b08a727f2b8e085e84b154ab0e370f0 (in the history of the built commit) |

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

Latest release: 0.0.11, newer than the documented version (0.0.10).

## Reproduce

```bash
git clone https://github.com/thorwhalen/expertsmith && cd expertsmith
git checkout babe31ad3b08a727f2b8e085e84b154ab0e370f0
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
