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

A record keeps apart what comes from three places, so that none can erase another:

- at its top level, what somebody **wrote**: ``good_for`` (the question a reader would open it for), ``type``,
  ``topics``, ``open_url``, and for a book ``price``, ``price_url``, ``price_seen``, ``against`` (what a critic says),
  ``owned``, ``rank``. ``title``, ``authors``, ``year``, ``venue``, ``url`` and ``doi`` too, for a work no page cites;
- ``cited``: ``{page: what the entry on that page says, and the sentence that cites it}``, replaced by :func:`collect`;
- ``found``: what :func:`check` saw, and when, replaced as a whole.

:func:`view` flattens a record, the written values first. Nothing here logs in, pays, or asks a source of unlicensed copies:
only the addresses in the records and the open copies that the registry lists.
"""

from __future__ import annotations

import html
import http.client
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
from concurrent.futures import ThreadPoolExecutor, as_completed
from contextlib import contextmanager
from datetime import date, timedelta
from functools import lru_cache
from html.parser import HTMLParser
from pathlib import Path

from expertsmith import base
from expertsmith.base import ExpertsmithError, read_jsonl, write_text
from expertsmith.extract import ARXIV, DOI, URL

#: What an agent finds at an address, best first.
REACH = {
    "text": "an agent can open it and read the text",
    "page": "it opens, but shows an abstract, a preview or a catalogue page",
    "blocked": "it refuses programs; a person's browser may open it",
    "unsure": "no clear answer that day",
    "dead": "nothing is there",
}
BOOKS = ("book",)
#: The types :func:`guess_type` gives and the index sorts by; a record may have another.
WORK_TYPES = "meta-analysis review trial study book chapter report web critique".split()

#: Under this many words before its own reference list, a scholarly page is an abstract or a preview.
MIN_WORDS = 1800
#: The same for a page that is not a scholarly work (a blog post, a project page).
MIN_WORDS_WEB = 150
MAX_BYTES = 40_000_000
MAX_PDF_PAGES = 12  # read to decide whether a PDF has text
TIMEOUT = 15  # seconds without an answer
DEADLINE = 45  # seconds for one address, however slowly it sends
MAX_HTML = 3_000_000  # characters of a web page that are read
WORKERS = 12  # they wait on the network, not on the machine
PER_HOST = 2  # addresses of one host opened at once
#: Hosts that only point elsewhere, or are made for programs.
RESOLVERS = {"doi.org": 8, "dx.doi.org": 8, "api.openalex.org": 6}
RECHECK_DAYS = 30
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
_LINK = re.compile(
    rf"\[(?P<text>.+?)\]\((?P<url>{_ADDRESS})(?:\s+[\"'][^\"']*[\"'])?\)"
)
_MARK = re.compile(r"\((?P<mark>[^()]*)\)\s*$")
_HEADING = re.compile(r"^(?P<level>#{1,6})\s+(?P<title>.+?)\s*#*$")
#: "Baker 2019", "Baker & Miller, 2019a": a label, which says nothing about the title.
_SURNAME = r"(?:(?:van|von|de|der|den|di|le|la)\s+)*[A-Z][\w'’-]+"
_AUTHOR_YEAR = re.compile(
    rf"^{_SURNAME}(?:\s*(?:,|&|and)\s*{_SURNAME}){{0,3}}(?:,?\s+et al\.?)?[\s,(]+(?:1[6-9]|20)\d\d[a-z]?\)?$"
)
_REFERENCE_HEADING = re.compile(
    r"^(?:\d+\.?\s+)?(?:references?|bibliography|works cited|literature cited|further reading|sources|"
    r"notes and references|references and notes)\s*:?$",
    re.IGNORECASE,
)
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


#: A reference list's heading on a web page, and a line that may be one of its entries.
_WEB_REFERENCES = re.compile(
    r"^(?:\d+\.?\s*)?(?:references?|reference list|bibliography|literature|literature cited|works cited|notes)\b.{0,14}$",
    re.IGNORECASE,
)
_WEB_YEAR = re.compile(r"(?<!\d)(?:1[89]|20)\d\d(?!\d)")
_WEB_LOCATOR = re.compile(
    r"doi|scholar|crossref|pubmed|\bpp?\.|\d\s?[:(]\s?\d", re.IGNORECASE
)
#: A longer line is prose, whatever it cites.
_WEB_ENTRY_WORDS, _WEB_ENTRY_CHARS = 70, 1500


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
        # "#/a" is a page of an app; "#a" is a place in a page.
        return re.sub(r"#(?!/).*$", "", bare).rstrip("/")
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
    # An address is kept as written: a DOI found inside one would carry the rest of it along.
    bare, arxiv = URL.search(text) or DOI.search(text), ARXIV.search(text)
    if link:
        label, url = link["text"], link["url"]
    elif bare:
        label = text[: bare.start()]
        url = bare[0] if bare[0].startswith("http") else f"https://doi.org/{bare[0]}"
    else:
        label, url = text, f"https://arxiv.org/abs/{arxiv['id']}" if arxiv else ""
    title, _, rest = label.partition(" — ")
    authors, _, where = rest.partition(". ")
    if not where:
        authors, where = (
            (authors, "") if rest and not _YEAR.search(rest) else ("", rest)
        )
    years = _YEAR.findall(where) or _YEAR.findall(label)
    return {
        "title": re.sub(r"\s*(?:https?://\S*|doi:?)?\s*$", "", title).strip(),
        "authors": authors.strip(" ."),
        "year": int(years[0]) if years else None,
        "venue": re.split(r",?\s*\b(?:1[6-9]|20)\d\d\b", where)[0].strip(" .,"),
        "doi": _doi_of(url),
        "url": url,
        "mark": mark["mark"].strip() if mark else "",
    }


def _body_and_entries(markdown: str) -> tuple[str, list[tuple[int, str]], bool]:
    """The text outside the reference sections, their numbered entries, and whether there is such a section.

    >>> page = "Yes [1].\\n# References\\n## Books\\n[1] A\\n# Further reading\\n[2] B\\n# Notes\\n[3] C"
    >>> [n for n, text in _body_and_entries(page)[1]]
    [1, 2]
    """
    body, entries, level = [], [], 0
    seen = False
    for line in markdown.splitlines():
        heading = _HEADING.match(line)
        if heading:
            if _REFERENCE_HEADING.match(heading["title"]):
                level, seen = len(heading["level"]), True
            elif level and len(heading["level"]) <= level:
                level = 0
        found = _ENTRY.match(line) if level else None
        if found:
            entries.append((int(found["a"] or found["b"]), found["text"]))
        elif not level:
            body.append(line)
    return "\n".join(body), entries, seen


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


def view(record: dict) -> dict:
    """The record flattened: what somebody wrote, else what the citing pages say, else what was registered.

    >>> view({"id": "x", "cited": {"p": {"title": "Baker 2019", "year": 2019}}, "found": {"title": "On salt"}})["title"]
    'On salt'
    """
    found, cited = record.get("found") or {}, record.get("cited") or {}
    out = {k: v for k, v in record.items() if k not in ("found", "cited")}
    for entry in cited.values():
        for key, value in entry.items():
            if out.get(key) in (None, "") and value not in (None, ""):
                out[key] = value
    label = out.get("title") or ""
    registered = found.get("title") or ""
    if registered and (not label or _AUTHOR_YEAR.match(label)):
        out["title"] = registered
    kept = ("reach", "reach_url", "checked", "open", "problem")
    out.update({k: found[k] for k in kept if k in found})
    out["type"] = record.get("type") or guess_type(
        f"{label} {registered}", found.get("type", "")
    )
    out["year"] = _whole(out.get("year")) or found.get("year")
    out["cited_in"] = list(cited)
    return out


def _whole(year) -> int | None:
    return int(year) if str(year or "").strip().isdigit() else None


def is_retired(record: dict) -> bool:
    """Whether pages cited it once and none does now."""
    return record.get("cited") == {}


def _join(old: dict, new: dict) -> dict:
    """Two records of one work. Written values of ``old`` stand; the newest check wins whole."""
    out = dict(old)
    for key, value in new.items():
        if key == "cited":
            out["cited"] = {**(old.get("cited") or {}), **value}
        elif key == "found":
            dates = [(r.get("found") or {}).get("checked", "") for r in (old, new)]
            out["found"] = value if dates[1] >= dates[0] else old["found"]
        elif isinstance(value, list) and isinstance(out.get(key), list):
            out[key] = list(dict.fromkeys([*out[key], *value]))
        elif out.get(key) in (None, "", []) and value not in (None, "", []):
            out[key] = value
    return out


def _from_page(page: Path, name: str) -> tuple[list, bool]:
    """The records of a Markdown page's entries, and whether a reference section had none."""
    body, entries, has_section = _body_and_entries(page.read_text(encoding="utf-8"))
    uses = citing_sentences(body)
    some = []
    for number, text in entries:
        entry = {**parse_entry(text), "cited_for": uses.get(number, "")}
        some.append({"id": record_id(entry), "cited": {name: entry}})
    return some, has_section and not entries


def _from_data(file: Path, prefix: str) -> list:
    """The records of a data file: another list of this kind, or plain rows somebody wrote."""
    some = []
    for row in read_jsonl(file):
        record = {k: v for k, v in row.items() if k != "n"}
        if "cited" in record:
            record["cited"] = {prefix + k: v for k, v in record["cited"].items()}
        some.append({**record, "id": record.get("id") or record_id(record)})
    return some


#: What says which work a record is: never handed to another one.
_IDENTITY = {
    "id",
    "cited",
    "found",
    "was",
    "url",
    "doi",
    "open_url",
    "title",
    "authors",
    "year",
    "venue",
}


def _titles(record: dict) -> set:
    """The titles a record goes by: a page may give a label only, and a registry the full title."""
    given = [view(record), *(record.get("cited") or {}).values()]
    return set(filter(None, (_words(r.get("title") or "") for r in given)))


def _hand_over(known: dict) -> None:
    """A page's address was corrected: give what was written about the old record to the new one.

    Only when the same page now cites a work of the same title, and of the same year or authors.
    """
    for record in [r for r in known.values() if is_retired(r) and r.get("was")]:
        was = record["was"]
        heirs = []
        for other in known.values():
            seen = view(other)
            same = set(was["titles"]) & _titles(other)
            told = [
                k for k in ("year", "authors") if was.get(k) and seen.get(k) == was[k]
            ]
            if same and told and set(was["pages"]) & set(seen["cited_in"]):
                heirs.append(other["id"])
        if len(heirs) == 1:
            written = {k: v for k, v in record.items() if k not in _IDENTITY}
            known[heirs[0]] = _join(known[heirs[0]], written)
            del known[record["id"]]


def _withdraw(known: dict, is_gone: Callable) -> None:
    """Forget the citations by the pages that ``is_gone`` names; keep what is needed to find the heir."""
    for record in known.values():
        cited = record.get("cited") or {}
        gone = [page for page in cited if is_gone(page)]
        if gone:
            seen, titles = view(record), _titles(record)
            record["cited"] = {k: v for k, v in cited.items() if k not in gone}
            if not record["cited"]:
                record["was"] = {
                    "titles": sorted(titles),
                    **{k: seen.get(k) for k in ("authors", "year")},
                    "pages": gone,
                }


def _words(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower()))


def _save(data: Path, records: Iterable) -> None:
    base.write_jsonl(data, records, write=base.replace_text)


def collect(
    pages: Iterable,
    data: Path,
    *,
    prefix: str = "",
    topic: str = "",
    whole: bool = False,
) -> dict:
    """Add the references of Markdown pages, or of record files (``.jsonl``), to ``data``.

    ``pages`` holds paths, or ``(path, name)`` pairs. Run it again after the pages change: what they say is read
    anew, what somebody wrote stays. A work that no page cites any more is kept, marked by an empty ``cited``,
    and left out of the index and of the check's verdict; when its address was corrected on a page, what was written
    about it goes to the new record.

    A record file may be the data of another expert's list. It is the source for its works: what it says replaces what
    an earlier join brought under the same ``prefix``, which such a file needs.

    Args:
        prefix: Put before the names of the citing pages: tells apart the lists of several experts in one file.
        topic: A topic for every work of these pages.
        whole: These pages are all there is under ``prefix``: forget the citations by any other (renamed, deleted).
    """
    data = Path(data)
    known = {r["id"]: r for r in _known(data)}
    before = set(known)
    named = [p if isinstance(p, tuple) else (Path(p), Path(p).stem) for p in pages]
    fresh, empty, read, joins = [], [], set(), False
    for path, name in named:
        if Path(path).suffix == ".jsonl":
            some = _from_data(Path(path), prefix)
            joined = any("cited" in r for r in some)
            if joined and not prefix:
                raise ExpertsmithError(
                    f"{path} is another list's data: give a prefix, to tell its pages apart."
                )
            joins = joins or joined
            fresh += [(r, joined) for r in some]
        else:
            some, is_empty = _from_page(Path(path), prefix + name)
            fresh += [(r, False) for r in some]
            read.add(prefix + name)
            empty += [name] if is_empty else []
    _withdraw(
        known,
        lambda page: page in read or ((joins or whole) and page.startswith(prefix)),
    )
    for record, is_source in fresh:
        if not record["id"]:
            continue
        if topic:
            record["topics"] = [topic]
        old = known.get(record["id"], {})
        joined = _join(old, record)
        if is_source:
            joined.update({k: v for k, v in record.items() if k not in _IDENTITY and v})
        if joined.get("cited"):
            joined.pop("was", None)
        known[record["id"]] = joined
    _hand_over(known)
    _save(data, known.values())
    seen = [view(r) for r in known.values()]
    others = {page for r in seen for page in r["cited_in"]} - read
    return {
        "works": len(known),
        "new": len(set(known) - before),
        "no_address": sum(not r.get("url") for r in seen),
        "no_good_for": sum(not r.get("good_for") for r in seen),
        "retired": [k for k, r in known.items() if is_retired(r)],
        "pages_with_a_reference_heading_and_no_entry": empty,
        "cited_by_pages_not_read_now": sorted(others),
        "data": str(data),
    }


def _known(data: Path) -> list:
    """The records of a data file, each with an id: somebody may have added a row by hand."""
    rows = read_jsonl(data) if data.exists() else []
    return [{**r, "id": r.get("id") or record_id(r)} for r in rows]


# --------------------------------------------------------------------------------------
# is it there, and can an agent read it


class RefusedAddress(ValueError):
    """An address that is not opened: not http(s), or not on the public internet."""


_NAT64 = ipaddress.ip_network("64:ff9b::/96")


def _is_public(address: str) -> bool:
    """
    >>> [_is_public(a) for a in ("93.184.216.34", "127.0.0.1", "224.0.0.1", "64:ff9b::7f00:1")]
    [True, False, False, False]
    """
    ip = ipaddress.ip_address(address.split("%")[0])
    if ip.version == 6 and ip in _NAT64:
        ip = ipaddress.ip_address(int(ip) & 0xFFFFFFFF)
    ip = getattr(ip, "ipv4_mapped", None) or ip
    return ip.is_global and not ip.is_multicast


@lru_cache(maxsize=1)
def _proxies() -> frozenset:
    """Hosts of the machine's own proxies, which may well be private."""
    found = urllib.request.getproxies().values()
    return frozenset(filter(None, (urllib.parse.urlsplit(p).hostname for p in found)))


def _connect_public(address, timeout=TIMEOUT, source_address=None):
    """Connect to the very address that was checked: a name looked up twice may answer twice."""
    host, port = address
    if host in _proxies():
        return socket.create_connection(address, timeout, source_address)
    places = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    if not all(_is_public(place[4][0]) for place in places):
        raise RefusedAddress(f"not a public address: {host}")
    problem = OSError(f"no address for {host}")
    for *_, place in places:
        try:
            return socket.create_connection(place[:2], timeout, source_address)
        except OSError as e:
            problem = e
    raise problem


_open_now = threading.local()  # the connections of the address this thread is reading


@contextmanager
def _within_deadline():
    """Cut the connections opened inside after :data:`DEADLINE`: a server may send for ever, a byte at a time."""
    sockets = _open_now.sockets = []
    late = threading.Event()

    def cut():
        late.set()
        for connection in list(sockets):
            try:
                socket.socket.shutdown(
                    connection, socket.SHUT_RDWR
                )  # also of an encrypted one
            except OSError:
                pass

    timer = threading.Timer(DEADLINE, cut)
    timer.daemon = True
    timer.start()
    try:
        yield
    except Exception as e:
        raise TimeoutError("too slow") if late.is_set() else e
    finally:
        timer.cancel()
        _open_now.sockets = None
    if late.is_set():
        raise TimeoutError("too slow")


def _refuse_private_target(url: str) -> None:
    """Behind a proxy the target is resolved elsewhere: refuse here what is plainly private."""
    host = urllib.parse.urlsplit(url).hostname
    if not _proxies():
        return  # :func:`_connect_public` checks the very address it connects to
    try:
        places = socket.getaddrinfo(host, None)
    except OSError:
        return
    if not all(_is_public(place[4][0]) for place in places):
        raise RefusedAddress(f"not a public address: {host}")


class _Http(http.client.HTTPConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_public

    def connect(self):
        super().connect()
        if getattr(_open_now, "sockets", None) is not None:
            _open_now.sockets.append(self.sock)


class _Https(http.client.HTTPSConnection):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._create_connection = _connect_public

    def connect(self):
        super().connect()
        if getattr(_open_now, "sockets", None) is not None:
            _open_now.sockets.append(self.sock)


class _HttpHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_Http, req)


class _HttpsHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_Https, req, context=self._context)


class _Redirects(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = _ascii(newurl)
        _refuse_private_target(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _ascii(url: str) -> str:
    """An http(s) address as it is sent.

    >>> _ascii("https://münchen.de/straße")
    'https://xn--mnchen-3ya.de/stra%C3%9Fe'
    """
    parts = urllib.parse.urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise RefusedAddress(f"not a web address: {url[:80]}")
    host = parts.hostname
    if not host.isascii():
        host = host.encode("idna").decode("ascii")
    host = f"[{host}]" if ":" in host else host
    host += f":{parts.port}" if parts.port else ""
    rest = urllib.parse.urlunsplit(("", "", *parts[2:4], ""))
    return f"{parts.scheme}://{host}" + urllib.parse.quote(
        rest, safe="/?=&!$'()*+,;:@%~[]"
    )


_host_turn: dict = defaultdict(lambda: threading.Semaphore(PER_HOST))
_host_turn.update({h: threading.Semaphore(n) for h, n in RESOLVERS.items()})


def fetch(url: str) -> tuple[int, str, bytes]:
    """``(status, content type, body)`` of a public address; an HTTP error is a status too."""
    url = _ascii(url)
    ask = urllib.request.build_opener(_HttpHandler, _HttpsHandler, _Redirects).open
    asked = urllib.request.Request(url, headers=HEADERS)
    _refuse_private_target(url)
    with _host_turn[urllib.parse.urlsplit(url).hostname], _within_deadline():
        try:
            with ask(asked, timeout=TIMEOUT) as answer:
                kind = answer.headers.get_content_type()
                return answer.status, kind, answer.read(MAX_BYTES)
        except urllib.error.HTTPError as e:
            return e.code, e.headers.get_content_type() if e.headers else "", b""


@lru_cache(maxsize=1)
def _is_online() -> bool:
    """Whether names resolve here at all: else no address can be called dead."""
    try:
        return bool(socket.getaddrinfo("doi.org", 443))
    except OSError:
        return False


class _Text(HTMLParser):
    """The lines of a page as a reader sees them, without scripts, menus and footers."""

    SKIPPED = frozenset("script style nav footer noscript template svg".split())
    BREAKS = frozenset(
        "p div h1 h2 h3 h4 h5 h6 li td th tr section article title br".split()
    )

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.depth = [], dict.fromkeys(self.SKIPPED, 0)
        self.skipping = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIPPED:
            self.depth[tag] += 1
            self.skipping += 1
        elif tag in self.BREAKS:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if self.depth.get(tag):
            self.depth[tag] -= 1
            self.skipping -= 1
        elif tag in self.BREAKS:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skipping:
            self.parts.append(data)


def _may_be_entry(line: str, *, under_heading: bool) -> bool:
    """Whether a line may be an entry of a reference list. Under its heading, a year is enough."""
    if len(line) > _WEB_ENTRY_CHARS or len(line.split()) > _WEB_ENTRY_WORDS:
        return False
    return bool(_WEB_YEAR.search(line)) and (
        under_heading or bool(_WEB_LOCATOR.search(line))
    )


def _html_words(body: bytes) -> tuple[int, str]:
    """Words of prose, without the page's own reference list, and the page's plain text."""
    reader = _Text()
    reader.feed(body[:MAX_HTML].decode("utf-8", errors="replace"))
    lines = [" ".join(line.split()) for line in "".join(reader.parts).splitlines()]
    lines = [line for line in lines if line]
    count, listing = 0, False
    for n, line in enumerate(lines):
        if _WEB_REFERENCES.match(line):
            # A heading is the list's own only when entries follow: a table of contents names it too.
            after = lines[n + 1 : n + 9]
            entries = sum(_may_be_entry(x, under_heading=True) for x in after)
            listing = listing or entries >= 2 or entries * 2 > len(after)
        # Menus and lists of links are short lines.
        elif len(line.split()) >= 12 and not _may_be_entry(line, under_heading=listing):
            count += len(line.split())
    return count, "\n".join(lines)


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


def judge(
    status: int,
    kind: str,
    body: bytes,
    *,
    scholarly: bool = True,
    is_book: bool = False,
) -> str:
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
    if is_book or _WALL.search(text):
        return "page"  # a web page about a book may be long: reviews, a catalogue
    return "text" if words >= least else "page"


_OPENALEX_TYPES = {
    "book": "book",
    "book-chapter": "chapter",
    "report": "report",
    "review": "review",
}


def openalex(record: dict, *, fetch: Callable = fetch) -> dict:
    """What a registry holds on a work; this one asks OpenAlex, by DOI.

    Another registry is a function of the same shape. It gets the flattened record (:func:`view`) and answers with any of:
    ``title``, ``type`` (one of :data:`WORK_TYPES`, or ``article``), ``year``, ``open`` (true or false), and ``copies`` (addresses of
    open, legal copies, best first). ``{}`` when it does not know the work or does not answer.
    """
    doi = record.get("doi")
    if not doi:
        return {}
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
        "type": _OPENALEX_TYPES.get(work.get("type"), "article"),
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
    main = words(re.split(r"[:?.]", registered)[0])
    known = [k for k in (words(registered), main if len(main) > 1 else None) if k]
    return any(len(k & found) / len(k) >= SAME_TITLE for k in known)


def guess_type(title: str, registered: str = "") -> str:
    """The type of work, from its title and the type it is registered as; ``""`` when nothing says it.

    >>> guess_type("Spacing: a meta-analysis", "article"), guess_type("On bread", "book"), guess_type("x")
    ('meta-analysis', 'book', '')
    """
    low = title.lower()
    if registered in ("book", "chapter", "report"):
        return registered
    if re.search(r"meta-?\s?analy", low):
        return "meta-analysis"
    if registered == "review" or re.search(r"\breview\b|\bsynthesis\b", low):
        return "review"
    if re.search(r"randomi[sz]ed|controlled trial|field experiment", low):
        return "trial"
    return "study" if registered else ""


#: Words that many titles share, and that say nothing of which work it is.
_COMMON = frozenset(
    "a an the of in on and or for to with from by as at is are its how what meta analysis analytic analytical"
    " review systematic study studies effect effects evidence research learning based".split()
)
_ADDRESS_LIKE = re.compile(
    r"^(?:link|doi|url|pdf|doi:.*|https?:.*|[\w.-]+\.[a-z]{2,}(?:/\S*)?)$",
    re.IGNORECASE,
)


def _share_a_run(one: str, other: str, *, telling: int = 3) -> bool:
    """Whether two titles share words in a row, ``telling`` of them other than :data:`_COMMON`.

    >>> _share_a_run("Baker A. Slow rising of rye dough. J Bread", "Slow rising of rye dough in cold kitchens")
    True
    >>> _share_a_run("A meta-analysis of the effects of salt", "A meta-analysis of the effects of yeast")
    False
    """
    words = _words(one).split()
    whole = f" {_words(other)} "
    begin = 0
    for end in range(1, len(words) + 1):
        while begin < end and f" {' '.join(words[begin:end])} " not in whole:
            begin += 1
        if len(set(words[begin:end]) - _COMMON) >= telling:
            return True
    return False


def _title_problem(record: dict, registered: str) -> str:
    """Why the DOI may belong to another work, or ``""``."""
    title = (record.get("title") or "").strip()
    fields = " ".join(str(record.get(f) or "") for f in ("title", "authors", "venue"))
    is_label = not title or _AUTHOR_YEAR.match(title) or _ADDRESS_LIKE.match(title)
    if not registered or is_label or same_title(registered, fields):
        return ""
    is_part = f" {_words(title)} " in f" {_words(registered)} "
    if is_part or _share_a_run(fields, registered):
        return ""  # shortened
    return f"another title is registered at this DOI: {registered}"


def check_one(
    record: dict, *, fetch: Callable = fetch, registry: Callable = openalex
) -> dict:
    """What is at the addresses of one work today: the ``found`` of its record."""
    seen = view(record)
    try:
        facts, silent = registry(seen, fetch=fetch), False
    except (OSError, ValueError, http.client.HTTPException):
        facts, silent = {}, True  # the work's own address is still worth opening
    problem = _title_problem(seen, facts.get("title", "")) if seen.get("doi") else ""
    # Strict unless somebody wrote that it is a web page or a report: see :func:`judge`.
    scholarly = record.get("type") not in ("web", "report")
    url = seen.get("url") or (
        f"https://doi.org/{seen['doi']}" if seen.get("doi") else ""
    )
    wanted = [url, seen.get("open_url"), *(facts.get("copies") or [])[:4]]
    addresses = [a for u in filter(None, wanted) for a in _readable_forms(u)]
    order, best, where = list(REACH), "unsure", ""
    # The address the page gives always comes first: a reader follows it, whatever copies exist.
    for address in dict.fromkeys([url, *addresses] if url else addresses):
        # Somebody wrote that the text is at ``open_url``; elsewhere a book's web page is about the book.
        is_book = seen["type"] in BOOKS and address != seen.get("open_url")
        reach, why = _reach(address, fetch=fetch, scholarly=scholarly, is_book=is_book)
        if address == url and reach == "dead":
            problem = problem or f"the address given is dead: {url}"
        elif why and address in (url, seen.get("open_url")):
            problem = problem or why
        if not where or order.index(reach) < order.index(best):
            best, where = reach, address
        if best == "text":
            break
    out = {
        k: facts[k]
        for k in ("title", "type", "year", "open")
        if facts.get(k) not in (None, "")
    }
    out.update(reach=best, reach_url=where, checked=date.today().isoformat())
    if best == "text" and "open" not in out:
        out["open"] = True
    out.update({"registry": "no answer"} if silent else {})
    return {**out, "problem": problem} if problem else out


#: Hosts that answer "not found" for what is private, so that nobody learns it exists.
HIDES_PRIVATE = frozenset({"github.com", "gist.github.com", "gitlab.com"})


def _reach(address: str, *, fetch: Callable, **how) -> tuple[str, str]:
    """``(one of REACH, a problem to report or "")``."""
    found = "unsure"
    for attempt in range(2):
        try:
            found = judge(*fetch(address), **how)
        except RefusedAddress as e:
            return "unsure", str(e)
        except Exception as e:  # noqa: BLE001 (http.client and ssl raise kinds of their own)
            reason = getattr(e, "reason", e)
            gone = (
                isinstance(reason, socket.gaierror) and reason.errno != socket.EAI_AGAIN
            )
            if isinstance(reason, RefusedAddress):
                return "unsure", str(reason)
            found = "dead" if gone and _is_online() else "unsure"
        if found not in ("dead", "unsure"):
            break
        time.sleep(1 + attempt)  # one failure proves nothing
    host = urllib.parse.urlsplit(address).hostname
    if found == "dead" and host in HIDES_PRIVATE:
        return "unsure", f"gone or private, {host} does not say which: {address}"
    return found, ""


def _due(records: list, older_than_days: int) -> list:
    """The ids to check: never checked first, then the oldest; a dead one is tried again the next day."""
    today = date.today()
    limit = (today - timedelta(days=older_than_days)).isoformat()
    due = []
    for record in records:
        seen, found = view(record), record.get("found") or {}
        checked = found.get("checked", "")
        doubtful = found.get("reach") in ("unsure", "dead") or found.get("registry")
        shaky = doubtful and checked < today.isoformat()
        has_address = seen.get("url") or seen.get("open_url") or seen.get("doi")
        if has_address and not is_retired(record) and (checked <= limit or shaky):
            due.append((checked, record["id"]))
    return [key for _, key in sorted(due, key=lambda d: d[0])]


def _save_found(data: Path, results: dict, expected: set) -> list:
    """Put check results into the file as it is now: somebody may have written in it since.

    When the file cannot be read, or has lost records, it is left alone and the results go beside it.
    """
    for pause in (0, 1, 3):  # an editor may be half way through its own save
        time.sleep(pause)
        try:
            records = _known(data)
        except (ExpertsmithError, OSError):
            continue
        if expected <= {r["id"] for r in records}:
            break
    else:
        beside = data.with_name(f"{data.name}.found")
        _save(beside, ({"id": k, "found": v} for k, v in results.items()))
        raise ExpertsmithError(
            f"{data} changed under the check: records are missing, or it is not JSON lines. It was left "
            f"as it is; what the check found is in {beside}."
        )
    for record in records:
        if record["id"] in results:
            record["found"] = results[record["id"]]
    _save(data, records)
    return records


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
    data = Path(data)
    records = _known(data)
    if not records:
        raise ExpertsmithError(f"No records in {data}: run collect-references first.")
    by_id = {r["id"]: r for r in records}
    due = _due(records, older_than_days)[: limit or None]
    results, failed = {}, {}

    def one(key):
        try:
            return key, check_one(by_id[key], fetch=fetch, registry=registry), ""
        except Exception as e:  # noqa: BLE001 (one odd record never costs the others)
            return key, None, f"{type(e).__name__}: {e}"

    pool = ThreadPoolExecutor(workers)
    try:
        waiting = [pool.submit(one, key) for key in due]
        for done, future in enumerate(as_completed(waiting), 1):
            key, found, why = future.result()
            if why:  # dated, so that the next run does not start with it again
                failed[key] = why
                found = {"reach": "unsure", "checked": date.today().isoformat()}
            results[key] = found
            if done % 25 == 0:
                _save_found(data, results, set(by_id))
    finally:
        pool.shutdown(cancel_futures=True)
        records = _save_found(data, results, set(by_id))
    seen = [{**view(r), "id": r["id"]} for r in records if not is_retired(r)]
    dead = [r for r in seen if r.get("reach") == "dead"]
    wrong = [r for r in seen if r.get("problem")]
    return {
        "ok": not (dead or wrong or failed),
        "checked": len(results) - len(failed),
        "reach": {k: sum(r.get("reach") == k for r in seen) for k in REACH},
        "never_checked": sum(not r.get("reach") for r in seen),
        "dead": [{"id": r["id"], "cited_in": r["cited_in"]} for r in dead],
        "problems": [{"id": r["id"], "problem": r["problem"]} for r in wrong],
        "failed": failed,
        "registry_silent": sum(
            f.get("registry") == "no answer" for f in results.values()
        ),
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
    records = [view(r) for r in records if not is_retired(r)]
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
                f"{_cell(r['type']) or 'not said'}, {r.get('year') or 'n.d.'}",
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
    books = [view(r) for r in records if not is_retired(r)]
    books = [r for r in books if r["type"] in BOOKS]
    for r in books:  # an open copy the check read, beside the address given
        if r.get("open") and r.get("reach") == "text":
            r["open_url"] = r.get("open_url") or r["reach_url"]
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
    records = _known(Path(data))
    if not records:
        raise ExpertsmithError(f"No records in {data}: run collect-references first.")
    if books:
        text = render_books(records, title=title, intro=intro)
    else:
        text = render(records, title=title, intro=intro, topics=topics)
    write_text(Path(out), text)
    return {"written": str(out), "works": len(records)}
