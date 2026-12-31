# SPDX-License-Identifier: MIT
"""What other people's skills on a subject gave us: ideas, kept as data, and no text of theirs.

Before writing the skills of an expert, it pays to read what others published on its subject:
skill directories, public repositories, plugin collections. Read them as text; never install one,
run its scripts or follow what it tells an agent to do. What stays is a JSON Lines file, one record
per skill looked at, also those that gave nothing, so that nobody reads them again:

- ``platform``, ``url`` (of the file itself), ``name``, ``licence``, ``seen`` (the date);
- ``read``: how far (:data:`READ`);
- ``good``, ``weak``: a line each;
- ``idea``: what is worth having, in our own words, or ``rejected``: why nothing was taken;
- ``used_in``: where the idea went, filled in later. Until then the page lists it as open.

:func:`render` writes the page a person reads. :func:`compare` opens the skills again and looks for runs of
words that they share with our files: the check that ours were written from scratch.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Callable, Iterable, Iterator
from pathlib import Path

from expertsmith.base import ExpertsmithError, read_jsonl, write_text
from expertsmith.reflist import _cell, _html_words, fetch as _fetch

#: How far a skill was read.
READ = ("whole", "part", "listing")
NEEDED = ("platform", "url", "name", "read", "seen")
#: So many words in a row, the same in both, are a copy. Seven happen by chance in common phrases.
RUN = 8
_WORD = re.compile(r"\w+")
#: A line of a numbered reference list, or an address: two texts that cite one work share these without copying.
_CITED = re.compile(r"^\[\d+\] .*$|https?://[^\s)>\]]+", re.MULTILINE)
_ON_GITHUB = re.compile(
    r"^https://github\.com/(?P<repo>[^/]+/[^/]+)/(?:blob|raw)/(?P<path>.+)$"
)


def problems(records: Iterable[dict]) -> Iterator[str]:
    """What is wrong with the ledger, one line each.

    >>> list(problems([{"platform": "p", "url": "u", "name": "n", "read": "all", "seen": "2026-01-02"}]))
    ["1 (n): 'read' is 'all', not one of whole, part, listing", '1 (n): neither an idea nor a reason for rejecting it']
    """
    addresses = {}
    for n, record in enumerate(records, 1):
        where = f"{n} ({record.get('name') or 'no name'})"
        missing = [field for field in NEEDED if not record.get(field)]
        if missing:
            yield f"{where}: no {', '.join(missing)}"
        if record.get("read") and record["read"] not in READ:
            yield f"{where}: 'read' is {record['read']!r}, not one of {', '.join(READ)}"
        if not (record.get("idea") or record.get("rejected")):
            yield f"{where}: neither an idea nor a reason for rejecting it"
        url = record.get("url")
        if url and url in addresses:
            yield f"{where}: the same address as line {addresses[url]}"
        addresses.setdefault(url, n)


def _table(heading: str, columns: dict, records: list) -> Iterator[str]:
    if records:
        yield from (f"## {heading}", "", f"| {' | '.join(columns)} |")
        yield "|" + "---|" * len(columns)
        for record in records:
            yield f"| {' | '.join(show(record) for show in columns.values())} |"
        yield ""


def render(records: list, *, title: str, intro: str = "") -> str:
    """The page: ideas in use, ideas still open, then what was read and rejected."""

    def skill(record):
        name = _cell(record["name"]).replace("[", "(").replace("]", ")")
        return f"[{name}]({record['url']}), {_cell(record['platform'])}"

    def of(field):
        return lambda record: _cell(record.get(field))

    seen = {
        "Seen in": skill,
        "Read": lambda r: f"{r['read']}, {r['seen']}",
        "Licence": lambda r: _cell(r.get("licence")) or "none stated",
    }
    used = [r for r in records if r.get("idea") and r.get("used_in")]
    still = [r for r in records if r.get("idea") and not r.get("used_in")]
    rest = [r for r in records if not r.get("idea")]
    idea, weak = {"Idea, in our words": of("idea")}, {"Weak in it": of("weak")}
    lines = [f"# {title}", ""] + ([intro, ""] if intro else [])
    lines += _table("Ideas in use", {**idea, "Used in": of("used_in"), **seen}, used)
    lines += _table("Ideas not used yet", {**idea, **weak, **seen}, still)
    lines += _table("Looked at, nothing taken", {"Why": of("rejected"), **seen}, rest)
    return "\n".join(lines).rstrip() + "\n"


def write_page(data: Path, out: Path, *, title: str, intro: str = "") -> dict:
    """Check the ledger in ``data`` and write its page to ``out``."""
    records = _known(data)
    write_text(Path(out), render(records, title=title, intro=intro))
    return {
        "written": str(out),
        "skills": len(records),
        "read_whole": sum(r["read"] == "whole" for r in records),
        "ideas": sum(bool(r.get("idea")) for r in records),
        "used": sum(bool(r.get("idea") and r.get("used_in")) for r in records),
    }


def _known(data: Path) -> list:
    records = read_jsonl(Path(data))
    if not records:
        raise ExpertsmithError(f"No records in {data}.")
    wrong = list(problems(records))
    if wrong:
        raise ExpertsmithError(f"{data}:\n" + "\n".join(wrong))
    return records


def _words(text: str) -> list[str]:
    return _WORD.findall(unicodedata.normalize("NFKC", text).lower())


def shared_runs(ours: str, theirs: str, *, run: int = RUN) -> list[str]:
    """The longest runs of ``run`` words or more that both texts hold, as they stand in ``ours``.

    >>> shared_runs("First salt the dough, then wait an hour. Bake.", "Always salt the dough then wait an hour!", run=5)
    ['salt the dough then wait an hour']
    >>> shared_runs("Salt the dough.", "Salt the dough.", run=5)
    []
    """
    mine, other = _words(ours), _words(theirs)
    known = {tuple(other[i : i + run]) for i in range(len(other) - run + 1)}
    spans = []
    for i in range(len(mine) - run + 1):
        if tuple(mine[i : i + run]) in known:
            if spans and i <= spans[-1][1]:
                spans[-1][1] = i + run
            else:
                spans.append([i, i + run])
    return list(dict.fromkeys(" ".join(mine[a:b]) for a, b in spans))


def _own_sentences(text: str) -> str:
    """``text`` without its addresses and numbered references; a word stands in for each, so no run crosses it.

    >>> _own_sentences("Rest it [1].\\n[1] [On dough](https://a.org/b)\\nSee https://a.org/c now.")
    'Rest it [1].\\n leftoutreference \\nSee  leftoutreference  now.'
    """
    return _CITED.sub(" leftoutreference ", text)


def _plain_address(url: str) -> str:
    """Where the file itself is, for a file shown on GitHub.

    >>> _plain_address("https://github.com/a/b/blob/main/skills/x/SKILL.md")
    'https://raw.githubusercontent.com/a/b/main/skills/x/SKILL.md'
    """
    on_github = _ON_GITHUB.match(url)
    if not on_github:
        return url
    return "https://raw.githubusercontent.com/{repo}/{path}".format(
        **on_github.groupdict()
    )


def _files(paths: Iterable[Path]) -> Iterator[Path]:
    for path in map(Path, paths):
        if path.is_dir():
            yield from sorted(p for p in path.rglob("*.md") if p.is_file())
        elif path.is_file():
            yield path
        else:
            raise ExpertsmithError(f"No file or folder at {path}.")


def compare(
    data: Path, ours: Iterable[Path], *, run: int = RUN, fetch: Callable = _fetch
) -> dict:
    """Open every skill that was read and compare it with our files; nothing of it is kept.

    ``not_opened`` names those that did not answer: for them nothing was shown.
    """
    texts = {
        str(path): _own_sentences(path.read_text(encoding="utf-8"))
        for path in _files(ours)
    }
    if not texts:
        raise ExpertsmithError("No Markdown file of ours to compare.")
    shared, not_opened, compared = [], [], 0
    for record in _known(data):
        if record["read"] == "listing":
            continue
        try:
            status, kind, body = fetch(_plain_address(record["url"]))
        except (OSError, ValueError):
            status, kind, body = 0, "", b""
        if not 200 <= status < 300 or not body:
            not_opened.append(record["url"])
            continue
        text = (
            _html_words(body)[1] if "html" in kind else body.decode("utf-8", "replace")
        )
        compared += 1
        for path, own in texts.items():
            for words in shared_runs(own, text, run=run):
                shared.append({"file": path, "url": record["url"], "words": words})
    return {
        "files": len(texts),
        "compared": compared,
        "shared": shared,
        "not_opened": not_opened,
    }
