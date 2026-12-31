# SPDX-License-Identifier: MIT
"""A reference list kept as data: which work answers which question, and can an agent read it.

An expert that cites its sources should also send its reader to them. A bibliography in
prose does not say whether the address opens, whether the text is behind it, or what the work is
good for, and it goes stale in silence. Here the list is a JSON Lines file, one record per
work, and everything a person reads is generated from it:

1. :func:`collect`: read the reference entries of Markdown pages into records, joined by DOI or
   address. What a person or an agent wrote in a record is never overwritten.
2. :func:`check`: open every address and note what came back (:data:`REACH`), with the
   date. For a DOI it asks OpenAlex for the registered title and for open copies.
3. :func:`render`: the index as a Markdown page; :func:`render_books`: the ledger of books, the free
   ones apart from the ones to buy or borrow.

A record: ``id``, ``title``, ``authors``, ``year``, ``venue``, ``type``, ``doi``, ``url``, ``open_url``,
``good_for`` (the question a reader would open it for), ``cited_for`` (the sentence that cites it, found by
code), ``topics``, ``cited_in``, ``mark`` (how the citing page says it knows the work), and what :func:`check` found:
``reach``, ``reach_url``, ``checked``, ``open``, ``problem``. A book may also have ``price``, ``price_url``,
``price_seen``, ``against`` (what a critic says) and ``owned``.

Nothing here logs in, pays, or asks a source of unlicensed copies: only the addresses in the records and the
open copies that OpenAlex lists.
"""

from __future__ import annotations

import html
import io
import ipaddress
import json
import logging
import re
import socket
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

from expertsmith.base import ExpertsmithError, read_jsonl, write_jsonl, write_text
from expertsmith.extract import REFERENCE_TITLES

#: What an agent finds at an address, best first.
REACH = {
    "text": "an agent can open it and read the text",
    "page": "it opens, but shows an abstract, a preview or a catalogue page",
    "blocked": "it refuses programs; a person's browser may open it",
    "unsure": "no clear answer that day",
    "dead": "nothing is there",
}
#: Fields that :func:`collect` and :func:`check` find; every other one is the author's.
_FOUND = "cited_in cited_for reach reach_url checked open problem".split()
BOOKS = ("book",)
WORK_TYPES = "meta-analysis review trial study book chapter report web critique".split()

#: Under this many words before its own reference list, a scholarly page is an abstract or a preview.
MIN_WORDS = 1800
#: The same for a page that is not a scholarly work (a blog post, a project page).
MIN_WORDS_WEB = 150
MAX_BYTES = 40_000_000
MAX_PDF_PAGES = 12  # read to decide whether a PDF has text
TIMEOUT = 15
WORKERS = 12  # they wait on the network, not on the machine
PER_HOST = 2  # addresses of one host opened at once
#: Hosts that only point elsewhere, or are made for programs.
RESOLVERS = {"doi.org": WORKERS, "dx.doi.org": WORKERS, "api.openalex.org": 6}
RECHECK_DAYS = 30
MIN_TITLE_WORDS = 4  # "Baker 2019" says nothing about the title
SAME_TITLE = 0.6  # share of the registered title's words that the written one must have
CITED_FOR_WORDS = 30
HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; expertsmith reference check)",
    "Accept": "text/html,application/pdf,application/xml;q=0.9,*/*;q=0.8",
}
OPENALEX = "https://api.openalex.org/works/doi:"
OPENALEX_FIELDS = "title,type,publication_year,open_access,best_oa_location,locations"
EUROPE_PMC = "https://www.ebi.ac.uk/europepmc/webservices/rest/{}/fullTextXML"

_ADDRESS = r"https?://[^\s()]*(?:\([^\s()]*\)[^\s()]*)*"  # may hold balanced brackets
_ENTRY = re.compile(
    r"^\s*(?:[-*]\s+)?(?:\[(?P<a>\d+)\]|(?P<b>\d+)\.)\s+(?P<text>\S.*)$"
)
_LINK = re.compile(rf"\[(?P<text>.+?)\]\((?P<url>{_ADDRESS})\)")
_MARK = re.compile(r"\((?P<mark>[^()]*)\)\s*$")
_HEADING = re.compile(r"^#{1,6}\s+(?P<title>.+?)\s*#*$")
_DOI_URL = re.compile(r"doi\.org/(?P<doi>10\.\d{4,9}/[^\s?#]+)", re.IGNORECASE)
_YEAR = re.compile(r"\b(1[6-9]\d\d|20\d\d)\b")
_PMC = re.compile(r"\bPMC\d+\b", re.IGNORECASE)
_PMC_NUMBER = re.compile(r"ncbi\.nlm\.nih\.gov/(?:pmc/)?articles/(?:PMC)?(\d+)")
_WALL = re.compile(
    r"buy (?:this )?article|access this article|preview of subscription content|"
    r"purchase (?:access|pdf|article)|get access|log ?in via an institution|rent this article|"
    r"institutional subscriptions",
    re.IGNORECASE,
)
_CHALLENGE = re.compile(
    r"just a moment\.\.\.|verify(?:ing)? (?:that )?you are (?:a )?human|enable javascript and cookies|"
    r"checking your browser|captcha|unusual traffic|access denied",
    re.IGNORECASE,
)


# --------------------------------------------------------------------------------------
# pages to records


def _doi_of(url: str) -> str:
    """
    >>> _doi_of("https://doi.org/10.1000/ABC.1"), _doi_of("https://example.org")
    ('10.1000/abc.1', '')
    """
    found = _DOI_URL.search(urllib.parse.unquote(url or ""))
    return found["doi"].rstrip(".,;").lower() if found else ""


def record_id(record: dict) -> str:
    """What makes two records the same work: the DOI, else the address, else title and year.

    >>> record_id({"url": "https://www.example.org/a/"}), record_id({"title": "On Bread", "year": 1990})
    ('example.org/a', 'on bread 1990')
    """
    doi = (record.get("doi") or "").lower() or _doi_of(record.get("url", ""))
    if doi:
        return doi
    if record.get("url"):
        bare = re.sub(r"^https?://(www\.)?", "", record["url"].strip())
        return bare.split("#")[0].rstrip("/")
    words = " ".join(re.findall(r"\w+", record.get("title", "").lower()))
    return f"{words} {record.get('year') or ''}".strip()


def parse_entry(text: str) -> dict:
    """One bibliography entry as a record; what cannot be told apart stays in the title.

    >>> r = parse_entry("[On rising dough — Baker A, Miller B. J Bread, 2019;3:1-9](https://doi.org/10.1000/x1) (read)")
    >>> r["title"], r["authors"], r["venue"], r["year"], r["doi"], r["mark"]
    ('On rising dough', 'Baker A, Miller B', 'J Bread', 2019, '10.1000/x1', 'read')
    """
    link = _LINK.search(text)
    mark = _MARK.search(text[link.end() :] if link else text)
    label = link["text"] if link else text
    title, _, rest = label.partition(" — ")
    authors, _, where = rest.partition(". ")
    if not where:
        authors, where = (
            (authors, "") if rest and not _YEAR.search(rest) else ("", rest)
        )
    years = _YEAR.findall(where) or _YEAR.findall(label)
    url = link["url"] if link else ""
    return {
        "title": title.strip(),
        "authors": authors.strip(" ."),
        "year": int(years[0]) if years else None,
        "venue": re.split(r",?\s*\b(?:1[6-9]|20)\d\d\b", where)[0].strip(" .,"),
        "doi": _doi_of(url),
        "url": url,
        "mark": mark["mark"].strip() if mark else "",
    }


def _body_and_entries(markdown: str) -> tuple[str, list[tuple[int, str]]]:
    """The text before the last reference heading, and the numbered entries under it."""
    lines = markdown.splitlines()
    start = None
    for n, line in enumerate(lines):
        heading = _HEADING.match(line)
        if heading and REFERENCE_TITLES.match(heading["title"]):
            start = n
    if start is None:
        return markdown, []
    entries = []
    for line in lines[start + 1 :]:
        if _HEADING.match(line):
            break
        found = _ENTRY.match(line)
        if found:
            entries.append((int(found["a"] or found["b"]), found["text"]))
    return "\n".join(lines[:start]), entries


def _numbers(cited: str) -> Iterator[int]:
    """
    >>> list(_numbers("2, 4-6"))
    [2, 4, 5, 6]
    """
    for part in re.split(r"[,;\s]+", cited.strip()):
        ends = [int(x) for x in re.split(r"[-–]", part) if x.isdigit()]
        if ends:
            yield from range(ends[0], min(ends[-1], ends[0] + 50) + 1)


def citing_sentences(body: str) -> dict:
    """The first sentence, or table row, that cites each number: what the work was used for.

    >>> citing_sentences("Salt slows yeast [1]. Rye needs acid [2, 3].")[3]
    'Rye needs acid.'
    """
    found: dict = {}
    for line in body.splitlines():
        cells = line.strip().strip("|").replace("**", "").replace(" | ", ": ")
        for sentence in re.split(r"(?<=[.!?])\s+(?=[A-Z*\[])", cells):
            for group in re.findall(r"\[(\d[\d,;\s–-]*)\](?!\()", sentence):
                clean = re.sub(r"\s*\[\d[\d,;\s–-]*\]", "", sentence)
                words = re.sub(r"^[\s#>*-]+", "", clean).split()
                short = " ".join(words[:CITED_FOR_WORDS])
                short += "…" if len(words) > CITED_FOR_WORDS else ""
                for number in _numbers(group):
                    found.setdefault(number, short)
    return found


def _read(path: Path) -> list:
    return read_jsonl(path) if path.exists() else []


def _merged(old: dict, new: dict) -> dict:
    """``old`` completed with ``new``: a value already there stays, lists are joined."""
    out = dict(old)
    for key, value in new.items():
        if isinstance(value, list):
            out[key] = list(dict.fromkeys([*(out.get(key) or []), *value]))
        elif out.get(key) in (None, "") and value not in (None, ""):
            out[key] = value
    return out


def collect(
    pages: Iterable[Path], data: Path, *, root: Path | None = None, topic: str = ""
) -> dict:
    """Add the references of Markdown ``pages`` (or of record files, ``.jsonl``) to ``data``.

    Run it again after the pages change: the citing pages are worked out anew, what was
    written by hand stays, and a record that no page cites any more is reported, not deleted.
    """
    pages = [Path(p) for p in pages]
    known = {r["id"]: r for r in _read(data)}
    before = set(known)
    names = {_name(p, root) for p in pages}
    for record in known.values():
        gone = names & set(record.get("cited_in") or [])
        if gone:
            record["cited_in"] = [c for c in record["cited_in"] if c not in gone]
            record.pop("cited_for", None)
    for page in pages:
        if page.suffix == ".jsonl":
            fresh = [{k: v for k, v in r.items() if k != "n"} for r in read_jsonl(page)]
        else:
            body, entries = _body_and_entries(page.read_text(encoding="utf-8"))
            uses = citing_sentences(body)
            fresh = [
                {
                    **parse_entry(text),
                    "cited_in": [_name(page, root)],
                    "cited_for": uses.get(number, ""),
                }
                for number, text in entries
            ]
        for record in fresh:
            record["doi"] = (
                record.get("doi") or _doi_of(record.get("url", ""))
            ).lower()
            if topic:
                record["topics"] = [topic]
            key = record_id(record)
            if key:
                known[key] = _merged(known.get(key, {"id": key}), record)
    write_jsonl(data, known.values())
    return {
        "works": len(known),
        "new": len(set(known) - before),
        "no_address": sum(not r.get("url") for r in known.values()),
        "no_good_for": sum(not r.get("good_for") for r in known.values()),
        "cited_nowhere": [k for k, r in known.items() if not r.get("cited_in")],
        "data": str(data),
    }


def _name(page: Path, root: Path | None) -> str:
    page = page.resolve()
    if root and page.is_relative_to(Path(root).resolve()):
        page = page.relative_to(Path(root).resolve())
        return page.with_suffix("").as_posix()
    return page.stem


# --------------------------------------------------------------------------------------
# is it there, and can an agent read it


class _OnlyPublic(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only to a public http(s) address."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        _refuse_private(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _refuse_private(url: str) -> None:
    """Raise unless ``url`` is http(s) on a public host: a list may come from someone else."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"not a web address: {url[:80]}")
    for *_, address in socket.getaddrinfo(parts.hostname, parts.port or 443):
        if not ipaddress.ip_address(address[0].split("%")[0]).is_global:
            raise ValueError(f"not a public address: {parts.hostname}")


_host_turn: dict = defaultdict(lambda: threading.Semaphore(PER_HOST))
_host_turn.update({h: threading.Semaphore(n) for h, n in RESOLVERS.items()})


def fetch(url: str) -> tuple[int, str, bytes]:
    """``(status, content type, body)`` of a public address; an HTTP error is a status too."""
    url = urllib.parse.quote(url, safe=":/?#[]@!$&'()*+,;=%~")
    _refuse_private(url)
    with _host_turn[urllib.parse.urlsplit(url).hostname]:
        return _get(url)


def _get(url: str) -> tuple[int, str, bytes]:
    opener = urllib.request.build_opener(_OnlyPublic)
    try:
        with opener.open(
            urllib.request.Request(url, headers=HEADERS), timeout=TIMEOUT
        ) as answer:
            kind = answer.headers.get_content_type()
            return answer.status, kind, answer.read(MAX_BYTES)
    except urllib.error.HTTPError as e:
        return (
            e.code,
            e.headers.get_content_type() if e.headers else "",
            e.read(200_000),
        )


def _html_words(body: bytes) -> tuple[int, str]:
    """Words before the page's own reference list, and its plain text."""
    text = body.decode("utf-8", errors="replace")
    text = re.sub(
        r"(?is)<(script|style|nav|footer|noscript|template)\b.*?</\1>", " ", text
    )
    text = re.sub(r"(?i)</(p|div|h\d|li|td|section|title)>|<br\s*/?>", "\n", text)
    text = html.unescape(re.sub(r"(?s)<[^>]+>", " ", text))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    end = len(lines)
    for n, line in enumerate(lines):
        # The last heading of that name: a table of contents may name it at the top.
        if line.lower() in ("references", "bibliography", "literature cited"):
            end = n
    # Prose only: menus and lists of links are made of short lines.
    prose = [x for x in lines[:end] if len(x.split()) >= 12]
    return sum(len(x.split()) for x in prose), "\n".join(lines)


def _pdf_words(body: bytes) -> int:
    """Words in the first pages of a PDF, as many as its whole length would give."""
    from pypdf import PdfReader

    # It reports every odd font it meets, by the hundred lines.
    logging.getLogger("pypdf").setLevel(logging.CRITICAL)
    pages = PdfReader(io.BytesIO(body)).pages
    some = [
        pages[n].extract_text() or "" for n in range(min(len(pages), MAX_PDF_PAGES))
    ]
    return round(sum(len(t.split()) for t in some) * len(pages) / max(len(some), 1))


def judge(status: int, kind: str, body: bytes, *, scholarly: bool = True) -> str:
    """Which of :data:`REACH` an answer is.

    A mistake costs more one way: an agent told "text" that finds a preview may answer from
    the preview, while one told "page" only looks for another copy. So doubt means "page".

    >>> judge(404, "text/html", b""), judge(403, "text/html", b""), judge(503, "text/html", b"")
    ('dead', 'blocked', 'unsure')
    >>> judge(200, "text/html", b"<p>" + b"word " * 5000 + b"</p>")
    'text'
    >>> judge(200, "text/html", b"<p>Buy this article</p><p>" + b"word " * 5000 + b"</p>")
    'page'
    """
    if status in (404, 410):
        return "dead"
    if status in (401, 402, 403, 405, 406, 418, 429, 451):
        return "blocked"
    if status >= 400:
        return "unsure"
    least = MIN_WORDS if scholarly else MIN_WORDS_WEB
    if body[:1024].lstrip().startswith(b"%PDF"):
        try:
            return "text" if _pdf_words(body) >= least else "page"
        except Exception:  # noqa: BLE001 (a broken or locked PDF: it opens, and cannot be read)
            return "page"
    if kind and not re.search(r"html|xml|text/", kind):
        return "page"
    words, text = _html_words(body)
    if words < MIN_WORDS_WEB and _CHALLENGE.search(text):
        return "blocked"
    if scholarly and _WALL.search(text):
        return "page"
    return "text" if words >= least else "page"


def openalex(doi: str, *, fetch: Callable = fetch) -> dict:
    """What OpenAlex holds on a DOI: registered title, type, year, whether it is open, and its open copies.

    ``{}`` when it does not know the DOI or does not answer.
    """
    address = f"{OPENALEX}{urllib.parse.quote(doi, safe='/')}?select={OPENALEX_FIELDS}"
    for pause in (0, 2, 6):
        time.sleep(pause)
        status, _, body = fetch(address)
        if status != 429:
            break
    if status != 200:
        return {}
    work = json.loads(body)
    copies = []
    places = [work.get("best_oa_location"), *(work.get("locations") or [])]
    for place in filter(None, places):
        if place.get("is_oa"):
            copies += [place.get("pdf_url"), place.get("landing_page_url")]
    return {
        "title": work.get("title") or "",
        "type": work.get("type") or "",
        "year": work.get("publication_year"),
        "open": (work.get("open_access") or {}).get("is_oa"),
        "copies": list(dict.fromkeys(filter(None, copies))),
    }


def _readable_forms(url: str) -> list[str]:
    """The address, preceded by a form of it that programs may read, when one is known.

    >>> _readable_forms("https://pmc.ncbi.nlm.nih.gov/articles/PMC123")[0]
    'https://www.ebi.ac.uk/europepmc/webservices/rest/PMC123/fullTextXML'
    >>> _readable_forms("https://arxiv.org/abs/2101.00001")[0]
    'https://arxiv.org/pdf/2101.00001'
    """
    number = _PMC_NUMBER.search(url)
    pmc = f"PMC{number[1]}" if number else ""
    if not pmc and "europepmc.org" in url and _PMC.search(url):
        pmc = _PMC.search(url)[0].upper()
    if pmc:
        return [EUROPE_PMC.format(pmc), url]
    if "arxiv.org/abs/" in url:
        return [url.replace("/abs/", "/pdf/"), url]
    return [url]


def same_title(registered: str, written: str) -> bool:
    """Whether two titles name one work, a subtitle left out or not.

    >>> same_title("On rising dough: a study of <i>yeast</i>", "On Rising Dough"), same_title("On salt", "On rye bread")
    (True, False)
    """

    def words(text):
        return set(
            re.findall(r"\w+", re.sub(r"<[^>]+>", "", html.unescape(text)).lower())
        )

    found = words(written)
    known = filter(None, (words(registered), words(re.split(r"[:?.]", registered)[0])))
    return any(len(k & found) / len(k) >= SAME_TITLE for k in known)


def guess_type(title: str, registered: str = "") -> str:
    """The type of work, from its title and the type it is registered as.

    >>> guess_type("Spacing: a meta-analysis", "article"), guess_type("On bread", "book"), guess_type("x", "article")
    ('meta-analysis', 'book', 'study')
    """
    low = title.lower()
    if re.search(r"meta-?\s?analy", low):
        return "meta-analysis"
    if registered == "review" or re.search(r"\breview\b|\bsynthesis\b", low):
        return "review"
    if re.search(r"randomi[sz]ed|controlled trial|field experiment", low):
        return "trial"
    names = {"book": "book", "book-chapter": "chapter", "report": "report"}
    return names.get(registered, "study" if registered else "web")


def check_one(
    record: dict, *, fetch: Callable = fetch, registry: Callable = openalex
) -> dict:
    """``record`` with what is at its addresses today: the best answer among them is kept."""
    out = {k: v for k, v in record.items() if k not in _FOUND[2:]}
    problem, copies = "", []
    if record.get("doi"):
        try:
            facts = registry(record["doi"], fetch=fetch)
        except (OSError, ValueError):
            facts = {}
        copies = facts.get("copies", [])
        if facts:
            out["open"] = facts["open"]
            out["year"] = out.get("year") or facts["year"]
            out["type"] = out.get("type") or guess_type(
                f"{record.get('title', '')} {facts['title']}", facts["type"]
            )
            fields = ("title", "authors", "venue")
            written = " ".join(str(record.get(f) or "") for f in fields)
            told = len(re.findall(r"\w+", written)) >= MIN_TITLE_WORDS
            if facts["title"] and told and not same_title(facts["title"], written):
                problem = f"another title is registered at this DOI: {facts['title']}"
            elif facts["title"] and not same_title(facts["title"], record["title"]):
                # Written "Baker 2019 — On salt": the title went into another field.
                out["title"] = facts["title"]
    out["type"] = out.get("type") or guess_type(record.get("title", ""))
    scholarly = out["type"] not in ("web", "report")
    wanted = [record.get("open_url"), *copies[:4], record.get("url")]
    addresses = [a for u in filter(None, wanted) for a in _readable_forms(u)]
    order = list(REACH)
    best, where = "unsure" if addresses else "", ""
    dead = []
    for address in dict.fromkeys(addresses):
        found = _reach(address, scholarly=scholarly, fetch=fetch)
        if found == "dead":
            dead.append(address)
        if not where or order.index(found) < order.index(best):
            best, where = found, address
        if best == "text":
            break
    # The written address matters by itself: a reader follows it, whatever copy exists.
    if record.get("url") in dead and best != "dead":
        problem = problem or f"the address given is dead: {record['url']}"
    if best:
        out.update(reach=best, reach_url=where, checked=date.today().isoformat())
        out["open"] = True if best == "text" else out.get("open")
    if problem:
        out["problem"] = problem
    return out


def _reach(address: str, *, scholarly: bool, fetch: Callable) -> str:
    for attempt in range(2):
        try:
            found = judge(*fetch(address), scholarly=scholarly)
        except socket.gaierror as e:
            found = "unsure" if e.errno == socket.EAI_AGAIN else "dead"
        except ValueError:
            return "dead"
        except (OSError, EOFError, RuntimeError):
            found = "unsure"
        except Exception:  # noqa: BLE001 (http.client raises its own kinds: one address never stops the run)
            found = "unsure"
        if found not in ("dead", "unsure"):
            break
        time.sleep(1 + attempt)  # one failure proves nothing
    return found


def _is_due(record: dict, older_than_days: int, today: date) -> bool:
    if not (record.get("url") or record.get("open_url") or record.get("doi")):
        return False
    seen = record.get("checked")
    limit = (today - timedelta(days=older_than_days)).isoformat()
    return not seen or seen <= limit or record.get("reach") in ("unsure", "dead")


def check(
    data: Path,
    *,
    older_than_days: int = RECHECK_DAYS,
    workers: int = WORKERS,
    limit: int = 0,
    fetch: Callable = fetch,
    registry: Callable = openalex,
) -> dict:
    """Check the records that are due, and write what was found into ``data`` as it goes.

    ``ok`` is false when an address is dead or a DOI belongs to another work.
    """
    records = _read(Path(data))
    if not records:
        raise ExpertsmithError(f"No records in {data}: run collect-references first.")
    today = date.today()
    due = [n for n, r in enumerate(records) if _is_due(r, older_than_days, today)]
    due = due[:limit] if limit else due

    def one(n):
        return n, check_one(records[n], fetch=fetch, registry=registry)

    with ThreadPoolExecutor(workers) as pool:
        for done, (n, record) in enumerate(pool.map(one, due), 1):
            records[n] = record
            if done % 25 == 0:
                write_jsonl(Path(data), records)
    write_jsonl(Path(data), records)
    dead = [r for r in records if r.get("reach") == "dead"]
    wrong = [r for r in records if r.get("problem")]
    return {
        "ok": not (dead or wrong),
        "checked": len(due),
        "reach": {k: sum(r.get("reach") == k for r in records) for k in REACH},
        "never_checked": sum(not r.get("reach") for r in records),
        "dead": [{"id": r["id"], "cited_in": r.get("cited_in", [])} for r in dead],
        "problems": [{"id": r["id"], "problem": r["problem"]} for r in wrong],
    }


# --------------------------------------------------------------------------------------
# records to pages


def _cell(text) -> str:
    return " ".join(str(text or "").replace("|", "/").split())


def _linked(record: dict) -> str:
    label = _cell(record.get("title")) or record["id"]
    label = label.replace("[", "(").replace("]", ")")
    url = record.get("url") or record.get("open_url") or record.get("reach_url")
    return f"[{label}]({url})" if url else label


def _read_at(record: dict) -> str:
    reach = record.get("reach") or "not checked"
    where = record.get("reach_url", "")
    if reach == "text":
        return f"[text]({where})"
    return reach


def _open(record: dict) -> str:
    return {True: "yes", False: "no"}.get(record.get("open"), "?")


def _by_topic(records: list, topics: dict) -> Iterator[tuple[str, list]]:
    """``(heading, records)``: each record once, under the first of its topics that is listed."""
    left = list(records)
    for topic, heading in topics.items():
        mine = [
            r for r in left if topic in (r.get("topics") or r.get("cited_in") or [])
        ]
        left = [r for r in left if r not in mine]
        if mine:
            yield heading, mine
    if left:
        yield ("Other works" if topics else ""), left


def render(
    records: list, *, title: str, intro: str = "", topics: dict | None = None
) -> str:
    """The index page: a row per work, the ones to open first at the top of each topic.

    Args:
        topics: ``{topic or citing page: heading}``, in the order wanted; a work goes under the first that fits.
    """
    seen = sorted({r["checked"] for r in records if r.get("checked")})
    when = f" Links tested {seen[0]}" if seen else " Links not tested yet"
    when += f" to {seen[-1]}." if seen and seen[0] != seen[-1] else "."
    count = {k: sum(r.get("reach") == k for r in records) for k in REACH}
    legend = "; ".join(
        f"**{k}** ({count[k]}): {v}" for k, v in REACH.items() if count[k]
    )
    lines = [f"# {title}", "", f"{len(records)} works.{when} {legend}.", ""]
    lines += [intro, ""] if intro else []
    kinds = {k: n for n, k in enumerate(WORK_TYPES)}
    reach = {k: n for n, k in enumerate(REACH)}
    for heading, some in _by_topic(records, topics or {}):
        lines += [f"## {heading}", ""] if heading else []
        lines += ["| Work | Type, year | Good for | Agent reads | Open | Cited in |"]
        lines += ["|---|---|---|---|---|---|"]
        some.sort(
            key=lambda r: (
                not r.get("good_for"),
                kinds.get(r.get("type"), 9),
                reach.get(r.get("reach"), 9),
                -(r.get("year") or 0),
            )
        )
        for r in some:
            by = _cell(r.get("authors"))
            who = f"; {by[:60]}{'…' if len(by) > 60 else ''}" if by else ""
            use = r.get("good_for") or (
                f"cited for: {r['cited_for']}" if r.get("cited_for") else ""
            )
            row = (
                f"{_linked(r)}{who}",
                f"{_cell(r.get('type'))}, {r.get('year') or 'n.d.'}",
                _cell(use),
                _read_at(r),
                _open(r),
                ", ".join(r.get("cited_in") or []),
            )
            lines.append(f"| {' | '.join(row)} |")
        lines.append("")
    return "\n".join(lines).rstrip() + "\n"


def render_books(records: list, *, title: str, intro: str = "") -> str:
    """The ledger of books: free ones with their link, then the ones to buy or borrow, then the owned."""
    books = [r for r in records if r.get("type") in BOOKS]
    owned = [r for r in books if r.get("owned")]
    free = [r for r in books if r.get("open_url") and r not in owned]
    rest = [r for r in books if r not in owned and r not in free]
    lines = [f"# {title}", ""] + ([intro, ""] if intro else [])

    def table(heading, some, *, last, value):
        if not some:
            return
        lines.extend([f"## {heading}", ""])
        lines.append(f"| Book | Why read it | Said against it | {last} |")
        lines.append("|---|---|---|---|")
        some = sorted(some, key=lambda r: (r.get("rank") or 999, r.get("title", "")))
        for r in some:
            who = f"{_cell(r.get('authors'))}, {r.get('year') or 'n.d.'}"
            row = (
                f"*{_linked(r)}*, {who}",
                _cell(r.get("good_for")),
                _cell(r.get("against")) or "not looked for",
                value(r),
            )
            lines.append(f"| {' | '.join(row)} |")
        lines.append("")

    def price(r):
        if not r.get("price"):
            return "not found"
        shown = _cell(r["price"])
        shown = f"[{shown}]({r['price_url']})" if r.get("price_url") else shown
        return f"{shown}, {r['price_seen']}" if r.get("price_seen") else shown

    def read_it(r):
        seen = f" ({r['reach']}, {r['checked']})" if r.get("checked") else ""
        return f"[open]({r['open_url']}){seen}"

    table("Free to read", free, last="Where", value=read_it)
    table("Not free: to buy or borrow", rest, last="Price seen", value=price)
    table("Already owned", owned, last="Where", value=lambda r: _cell(r["owned"]))
    return "\n".join(lines).rstrip() + "\n"


def write_page(
    data: Path,
    out: Path,
    *,
    title: str,
    intro: str = "",
    books: bool = False,
    topics=None,
) -> dict:
    """Write the index, or with ``books`` the ledger of books, from the records in ``data``."""
    records = _read(Path(data))
    if not records:
        raise ExpertsmithError(f"No records in {data}: run collect-references first.")
    if books:
        text = render_books(records, title=title, intro=intro)
    else:
        text = render(records, title=title, intro=intro, topics=topics)
    write_text(Path(out), text)
    return {"written": str(out), "works": len(records)}
