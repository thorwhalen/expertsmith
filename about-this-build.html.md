# About this build

This documentation was built on **2026-12-29 08:27 UTC** from commit 5397be7 on branch main, for **expertsmith 0.0.3** (from pyproject.toml).

#### WARNING
The documentation and the package may be misaligned:

- The documented version (0.0.3) is behind the latest release on PyPI (0.0.4): `pip install expertsmith` gives newer code than these docs describe.

## Source

|                     |                                           |
|---------------------|-------------------------------------------|
| Commit              | 5397be72cc0e39a89a27564cdca271ddddbe0183  |
| Branch              | main                                      |
| Tags at this commit | none                                      |
| Working tree        | clean                                     |
| Remote              | https://github.com/thorwhalen/expertsmith |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | thorwhalen/expertsmith                                                        |
| Run          | 52481409378                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 5397be72cc0e39a89a27564cdca271ddddbe0183 (in the history of the built commit) |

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

Latest release: 0.0.4, newer than the documented version (0.0.3).

## Reproduce

```bash
git clone https://github.com/thorwhalen/expertsmith && cd expertsmith
git checkout 5397be72cc0e39a89a27564cdca271ddddbe0183
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).
