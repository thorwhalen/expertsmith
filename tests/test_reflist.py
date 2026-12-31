"""The reference list: pages to records, addresses opened, records to pages. No network."""

import json

import pytest

from expertsmith import check_references, collect_references, reference_index, reflist
from expertsmith.base import ExpertsmithError, read_jsonl

PAGE = """# Bread

Salt slows yeast [1]. Rye needs acid [2].

| Question | Answer |
|---|---|
| Knead? | Not always [3] |

## REFERENCES

[1] [Salt and yeast: a meta-analysis — Baker A. J Bread, 2019;3:1-9](https://doi.org/10.1000/salt) (read)
[2] [Rye notes — Miller B. 2001](https://example.org/rye_(old)) (abstract)
[3] Kneading by hand, a book without an address, 1950
"""
LONG = b"<p>" + b"word " * 5000 + b"</p>"


def web(answers):
    """A ``fetch`` that answers from a dict, and notes what it was asked."""

    def fetch(url):
        fetch.asked.append(url)
        answer = answers.get(url, (404, "text/html", b""))
        if isinstance(answer, Exception):
            raise answer
        return answer

    fetch.asked = []
    return fetch


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(reflist.time, "sleep", lambda s: None)


@pytest.fixture
def data(tmp_path):
    (tmp_path / "bread.md").write_text(PAGE, encoding="utf-8")
    out = tmp_path / "refs.jsonl"
    collect_references(str(tmp_path / "bread.md"), data=str(out))
    return out


def by_id(data):
    return {r["id"]: r for r in read_jsonl(data)}


def test_collect_reads_entries_and_what_they_are_cited_for(data):
    known = by_id(data)
    assert len(known) == 3
    salt = known["10.1000/salt"]
    assert (salt["year"], salt["mark"], salt["cited_for"]) == (2019, "read", "Salt slows yeast.")
    assert known["example.org/rye_(old)"]["cited_in"] == ["bread"]


def test_collect_again_keeps_what_was_written_by_hand(data, tmp_path):
    records = read_jsonl(data)
    records[0]["good_for"] = "how much salt"
    data.write_text("\n".join(json.dumps(r) for r in records), encoding="utf-8")
    (tmp_path / "bread.md").write_text(PAGE.replace(" Rye needs acid [2].", "").replace("[2] [Rye", "[x] [Rye"))
    result = collect_references(str(tmp_path / "bread.md"), data=str(data))
    assert by_id(data)["10.1000/salt"]["good_for"] == "how much salt"
    assert result["works"] == 3 and result["new"] == 0
    assert result["cited_nowhere"] == ["example.org/rye_(old)"]


def test_check_prefers_an_open_copy_and_reports_what_is_dead(data):
    fetch = web(
        {
            "https://doi.org/10.1000/salt": (403, "text/html", b""),
            "https://repo.example.org/salt.html": (200, "text/html", LONG),
        }
    )

    def registry(doi, *, fetch):
        return {
            "title": "Salt and yeast",
            "type": "article",
            "year": 2019,
            "open": True,
            "copies": ["https://repo.example.org/salt.html"],
        }

    result = reflist.check(data, fetch=fetch, registry=registry)
    salt = by_id(data)["10.1000/salt"]
    assert (salt["reach"], salt["reach_url"]) == ("text", "https://repo.example.org/salt.html")
    assert salt["type"] == "meta-analysis" and "problem" not in salt
    assert not result["ok"]
    assert [d["id"] for d in result["dead"]] == ["example.org/rye_(old)"]
    assert result["never_checked"] == 1  # the one without an address


def test_a_doi_of_another_work_is_a_problem():
    record = {"id": "10.1/x", "doi": "10.1/x", "title": "On salt in rye bread", "url": "https://doi.org/10.1/x"}
    other = {"title": "Whales of the north sea", "type": "book", "year": 1900, "open": False, "copies": []}
    found = reflist.check_one(record, fetch=web({}), registry=lambda doi, *, fetch: other)
    assert "Whales" in found["problem"]


def test_an_entry_that_starts_with_its_author_gets_its_title():
    record = reflist.parse_entry("[Baker 2019 — Salt and yeast. J Bread](https://doi.org/10.1000/x)")
    facts = {"title": "Salt and yeast? A study of dough", "type": "article", "year": 2019, "open": False, "copies": []}
    found = reflist.check_one(record, fetch=web({}), registry=lambda doi, *, fetch: facts)
    assert found["title"] == "Salt and yeast? A study of dough"
    assert "another title" not in found.get("problem", "")


def test_checked_lately_is_left_alone_but_dead_is_tried_again(data):
    fetch = web({"https://doi.org/10.1000/salt": (200, "text/html", LONG)})
    nothing = lambda doi, *, fetch: {}  # noqa: E731
    reflist.check(data, fetch=fetch, registry=nothing)
    fetch.asked.clear()
    reflist.check(data, fetch=fetch, registry=nothing)
    assert set(fetch.asked) == {"https://example.org/rye_(old)"}


def test_one_broken_address_does_not_stop_the_run(data):
    fetch = web({"https://doi.org/10.1000/salt": RuntimeError("odd")})
    result = reflist.check(data, fetch=fetch, registry=lambda doi, *, fetch: {})
    assert result["reach"]["unsure"] == 1


@pytest.mark.parametrize("url", ["file:///etc/passwd", "http://127.0.0.1/x", "http://169.254.169.254/"])
def test_private_addresses_are_never_opened(url):
    with pytest.raises(ValueError):
        reflist.fetch(url)


def test_a_challenge_page_is_blocked_and_a_preview_is_a_page():
    assert reflist.judge(200, "text/html", b"<title>Just a moment...</title>") == "blocked"
    refs = b"<p>Short abstract of the work.</p><h2>References</h2>" + LONG
    assert reflist.judge(200, "text/html", refs) == "page"


def test_the_index_and_the_ledger_of_books(tmp_path):
    data = tmp_path / "refs.jsonl"
    rows = [
        {"id": "a", "title": "Free | bread", "authors": "A", "year": 1900, "type": "book", "url": "https://e.org/a", "open_url": "https://e.org/a", "good_for": "a start"},
        {"id": "b", "title": "Paid bread", "authors": "B", "year": 2020, "type": "book", "url": "https://e.org/b", "price": "£9", "price_url": "https://e.org/p", "price_seen": "2026-01-01"},
        {"id": "c", "title": "Paper", "year": 2021, "type": "trial", "url": "https://e.org/c", "topics": ["salt"], "reach": "text", "reach_url": "https://e.org/c.pdf", "checked": "2026-01-02"},
    ]
    data.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    topics = tmp_path / "topics.json"
    topics.write_text('{"salt": "Salt"}')
    reference_index(str(data), out=str(tmp_path / "index.md"), topics=str(topics))
    index = (tmp_path / "index.md").read_text()
    assert index.index("## Salt") < index.index("## Other works")
    assert "[text](https://e.org/c.pdf)" in index and "Free / bread" in index
    reference_index(str(data), out=str(tmp_path / "books.md"), books=True)
    books = (tmp_path / "books.md").read_text()
    assert books.index("Free to read") < books.index("Not free")
    assert "[£9](https://e.org/p), 2026-01-01" in books and "Paper" not in books


def test_nothing_collected_is_a_clear_error(tmp_path):
    with pytest.raises(ExpertsmithError, match="collect-references"):
        check_references(str(tmp_path / "none.jsonl"))
