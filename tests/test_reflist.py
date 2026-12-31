"""The reference list: pages to records, addresses opened, records to pages. No network."""

import json
import os
import socket
import threading
import time
from datetime import date
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from expertsmith import base, check_references, collect_references, reference_index, reflist
from expertsmith.base import ExpertsmithError, read_jsonl, replace_text, write_jsonl, write_text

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
WORDS = b"<p>" + b"word " * 5000 + b"</p>"
real_sleep = time.sleep
SALT, RYE = "10.1000/salt", "example.org/rye_(old)"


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


def holds(**facts):
    return lambda record, *, fetch: facts


nothing = holds()


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    monkeypatch.setattr(reflist.time, "sleep", lambda s: None)


@pytest.fixture
def pages(tmp_path):
    folder = tmp_path / "pages"
    folder.mkdir()
    (folder / "bread.md").write_text(PAGE, encoding="utf-8")
    return folder


@pytest.fixture
def data(tmp_path, pages):
    out = tmp_path / "refs.jsonl"
    collect_references(str(pages), data=str(out))
    return out


def by_id(data):
    return {r["id"]: r for r in read_jsonl(data)}


def write_in(data, key, **fields):
    write_jsonl(data, [{**r, **fields} if r["id"] == key else r for r in read_jsonl(data)])


# ---------------------------------------------------------------------------- collect


def test_collect_reads_entries_and_what_they_are_cited_for(data):
    known = {k: reflist.view(r) for k, r in by_id(data).items()}
    assert len(known) == 3
    salt = known[SALT]
    assert (salt["year"], salt["mark"], salt["cited_for"]) == (2019, "read", "Salt slows yeast.")
    assert known[RYE]["cited_in"] == ["bread"]


def test_collect_again_takes_the_pages_corrections_and_keeps_what_was_written(data, pages):
    write_in(data, SALT, good_for="how much salt")
    (pages / "bread.md").write_text(PAGE.replace("J Bread, 2019", "J Bread, 2020"), encoding="utf-8")
    result = collect_references(str(pages), data=str(data))
    salt = reflist.view(by_id(data)[SALT])
    assert (salt["good_for"], salt["year"]) == ("how much salt", 2020)
    assert (result["works"], result["new"], result["retired"]) == (3, 0, [])


def test_a_corrected_address_keeps_what_was_written_and_frees_the_verdict(data, pages):
    write_in(data, RYE, good_for="sour rye")
    reflist.check(data, fetch=web({"https://doi.org/10.1000/salt": (200, "", WORDS)}), registry=nothing)
    (pages / "bread.md").write_text(PAGE.replace("rye_(old)", "rye"), encoding="utf-8")
    collect_references(str(pages), data=str(data))
    assert RYE not in by_id(data)
    assert by_id(data)["example.org/rye"]["good_for"] == "sour rye"


def test_a_work_no_page_cites_any_more_is_kept_but_does_not_count(data, pages):
    write_in(data, RYE, good_for="sour rye")
    (pages / "bread.md").write_text(
        "\n".join(x for x in PAGE.replace(" Rye needs acid [2].", "").splitlines() if "[2]" not in x),
        encoding="utf-8",
    )
    assert collect_references(str(pages), data=str(data))["retired"] == [RYE]
    assert by_id(data)[RYE]["good_for"] == "sour rye"
    result = reflist.check(data, fetch=web({"https://doi.org/10.1000/salt": (200, "", WORDS)}), registry=nothing)
    assert result["ok"] and result["dead"] == []
    reference_index(str(data), out=str(data.with_suffix(".md")))
    assert "Rye" not in data.with_suffix(".md").read_text(encoding="utf-8")


def test_two_experts_in_one_file_keep_their_pages_apart_and_the_newest_check(data, tmp_path):
    joined = tmp_path / "all.jsonl"
    write_in(data, SALT, found={"reach": "dead", "checked": "2020-01-01", "problem": "gone"})
    collect_references(str(data), data=str(joined), prefix="bread-expert/")
    write_in(data, SALT, found={"reach": "text", "checked": "2020-02-01"})
    collect_references(str(data), data=str(joined), prefix="bread-expert/")
    collect_references(str(data), data=str(joined), prefix="other/")
    salt = by_id(joined)[SALT]
    assert salt["found"] == {"reach": "text", "checked": "2020-02-01"}
    assert set(salt["cited"]) == {"bread-expert/bread", "other/bread"}


@pytest.mark.parametrize(
    "entry, url",
    [
        ("[1] Baker A. Salt. 2019. https://doi.org/10.1000/salt", "https://doi.org/10.1000/salt"),
        ("[1] Baker A. Salt. 2019. doi:10.1000/salt", "https://doi.org/10.1000/salt"),
        ("1. Baker A. Salt. arXiv:2101.00001", "https://arxiv.org/abs/2101.00001"),
        ('[1] [Salt — Baker A](https://e.org/s "hover")', "https://e.org/s"),
    ],
)
def test_an_address_is_found_in_each_shape_of_entry(tmp_path, entry, url):
    (tmp_path / "p.md").write_text(f"So [1].\n\n# References\n\n### Papers\n\n{entry}\n", encoding="utf-8")
    out = tmp_path / "r.jsonl"
    collect_references(str(tmp_path / "p.md"), data=str(out))
    (record,) = read_jsonl(out)
    assert reflist.view(record)["url"] == url and "Salt" in reflist.view(record)["title"]


def test_all_reference_sections_are_read_and_an_unread_one_is_named(tmp_path):
    (tmp_path / "a.md").write_text(PAGE + "\n## Further reading\n\n[4] [More — C](https://e.org/m)\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("# References\n\nBaker (2019), Salt.\n", encoding="utf-8")
    result = collect_references(str(tmp_path), data=str(tmp_path / "r.jsonl"))
    assert result["works"] == 4
    assert result["pages_with_a_reference_heading_and_no_entry"] == ["b"]


def test_an_odd_line_separator_in_a_title_does_not_break_the_file(tmp_path):
    write_jsonl(tmp_path / "r.jsonl", [{"id": "a", "title": "Salt\u2028and yeast\x85"}])
    assert len(read_jsonl(tmp_path / "r.jsonl")) == 1


def test_an_interrupted_write_leaves_the_old_file(tmp_path):
    path = write_text(tmp_path / "f.txt", "old")
    with pytest.raises(UnicodeEncodeError):
        replace_text(path, "new \ud800")
    assert path.read_text(encoding="utf-8") == "old" and [p.name for p in tmp_path.iterdir()] == ["f.txt"]


# ------------------------------------------------------------------------------ check


def test_check_finds_an_open_copy_and_reports_what_is_dead(data):
    copy = "https://repo.example.org/salt.html"
    fetch = web({"https://doi.org/10.1000/salt": (403, "text/html", b""), copy: (200, "text/html", WORDS)})
    facts = {"title": "Salt and yeast", "type": "article", "year": 2019, "open": True, "copies": [copy]}

    def registry(record, *, fetch):
        return facts if record.get("doi") else {}

    result = reflist.check(data, fetch=fetch, registry=registry)
    salt = reflist.view(by_id(data)[SALT])
    assert (salt["reach"], salt["reach_url"], salt["type"]) == ("text", copy, "meta-analysis")
    assert "problem" not in salt
    assert not result["ok"] and [d["id"] for d in result["dead"]] == [RYE]
    assert result["never_checked"] == 1  # the one without an address


def test_a_dead_address_is_reported_though_a_copy_can_be_read(data):
    copy = "https://repo.example.org/salt.html"
    fetch = web({copy: (200, "text/html", WORDS), "https://example.org/rye_(old)": (200, "", WORDS)})
    result = reflist.check(data, fetch=fetch, registry=holds(copies=[copy]))
    assert {p["id"] for p in result["problems"]} >= {SALT} and not result["ok"]


def test_a_repository_that_may_be_private_is_not_called_dead(monkeypatch):
    monkeypatch.setattr(reflist.time, "sleep", lambda seconds: None)
    reach, why = reflist._reach("https://github.com/owner/repo/blob/main/a.md", fetch=web({}))
    assert reach == "unsure" and "private" in why
    assert reflist._reach("https://example.org/a.md", fetch=web({})) == ("dead", "")


def test_what_is_written_during_a_check_stays(data):
    def registry(record, *, fetch):
        write_in(data, SALT, good_for="written meanwhile")
        return {}

    reflist.check(data, fetch=web({}), registry=registry, workers=1)
    assert by_id(data)[SALT]["good_for"] == "written meanwhile"
    assert by_id(data)[SALT]["found"]["reach"] == "dead"


@pytest.mark.parametrize("error", [TypeError("x"), KeyError("title")])
def test_one_odd_record_never_costs_the_others(data, error):
    def registry(record, *, fetch):
        if record["id"] == SALT:
            raise error
        return {}

    result = reflist.check(data, fetch=web({}), registry=registry)
    assert list(result["failed"]) == [SALT] and not result["ok"]
    assert by_id(data)[RYE]["found"]["reach"] == "dead"


@pytest.mark.parametrize(
    "title, problem",
    [("Make It Stick", True), ("Whales", False), ("Baker 2019", False), ("Whales of the north", False)],
)
def test_a_doi_of_another_work_is_a_problem_and_never_replaces_the_title(title, problem):
    record = {"id": SALT, "doi": SALT, "title": title, "url": f"https://doi.org/{SALT}"}
    found = reflist.check_one(
        record, fetch=web({record["url"]: (200, "", WORDS)}), registry=holds(title="Whales of the north sea")
    )
    assert ("problem" in found) == problem
    assert record["title"] == title
    shown = reflist.view({**record, "found": found})["title"]
    assert shown == ("Whales of the north sea" if title == "Baker 2019" else title)


def test_a_preview_without_a_doi_is_a_page_unless_somebody_wrote_that_it_is_a_web_page():
    short = {"https://e.org/a": (200, "text/html", b"<p>" + b"word " * 200 + b"</p>")}
    record = {"id": "e.org/a", "url": "https://e.org/a", "title": "An essay"}
    assert reflist.check_one(record, fetch=web(short), registry=nothing)["reach"] == "page"
    record["type"] = "web"
    assert reflist.check_one(record, fetch=web(short), registry=nothing)["reach"] == "text"
    walled = {"https://e.org/a": (200, "text/html", b"<p>Buy this article</p><p>" + b"word " * 200 + b"</p>")}
    assert reflist.check_one(record, fetch=web(walled), registry=nothing)["reach"] == "page"


ENTRY = b"<li>Baker A, Miller B, Cook C. A long enough title on salt and yeast. J Bread 2019;3(2):1-9.</li>"


@pytest.mark.parametrize("heading", [b"References", b"References (100)", b"5. References", b"Bibliography"])
@pytest.mark.parametrize("after", [b"", b"<h2>References</h2><p>A tab beside.</p>"])
def test_a_reference_list_is_not_prose(heading, after):
    abstract = b"<p>" + b"word " * 200 + b"</p>"
    page = abstract + b"<h2>" + heading + b"</h2>" + ENTRY * 200 + after
    assert reflist.judge(200, "text/html", page) == "page"
    contents = b"<li>References</li>"
    assert reflist.judge(200, "text/html", contents + WORDS + page) == "text"


def test_a_challenge_page_is_blocked():
    assert reflist.judge(200, "text/html", b"<title>Just a moment...</title>") == "blocked"


def test_a_name_that_does_not_resolve_is_dead_only_when_names_resolve_at_all(monkeypatch):
    record = {"id": "x", "url": "https://gone.example/", "title": "A page"}
    fetch = web({record["url"]: socket.gaierror(socket.EAI_NONAME, "no")})
    for online, reach in ((True, "dead"), (False, "unsure")):
        monkeypatch.setattr(reflist, "_is_online", lambda online=online: online)
        assert reflist.check_one(record, fetch=fetch, registry=nothing)["reach"] == reach


def test_never_checked_come_first_and_a_dead_one_waits_a_day(data):
    today = date.today().isoformat()
    old = {"id": "old", "url": "https://e.org/old", "title": "Old", "found": {"reach": "dead", "checked": "2020-01-01"}}
    new = {"id": "new", "url": "https://e.org/new", "title": "New"}
    now = {"id": "now", "url": "https://e.org/now", "title": "Now", "found": {"reach": "dead", "checked": today}}
    write_jsonl(data, [old, now, new])
    fetch = web({})
    reflist.check(data, fetch=fetch, registry=nothing, limit=1)
    assert set(fetch.asked) == {"https://e.org/new"}
    reflist.check(data, fetch=fetch, registry=nothing)
    assert "https://e.org/now" not in fetch.asked


# ------------------------------------------------------------------------------ fetch


@pytest.mark.parametrize(
    "url", ["file:///etc/passwd", "http://127.0.0.1/x", "http://169.254.169.254/", "http://[::1]/"]
)
def test_private_addresses_are_never_opened(url):
    found = reflist.check_one({"id": "x", "url": url, "title": "x"}, registry=nothing)
    assert found["reach"] == "unsure" and "address" in found["problem"]


@pytest.fixture
def server(monkeypatch):
    """A local server that the guard is told to accept, by its port only."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/away":
                self.send_response(302)
                self.send_header("Location", "http://127.0.0.2:9/secret")
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.end_headers()
            for _ in range(200 if self.path == "/slow" else 1):
                try:
                    self.wfile.write(b"drip ")
                    self.wfile.flush()
                except OSError:
                    return
                threading.Event().wait(0.02)

        def log_message(self, *args):
            pass

    monkeypatch.setattr(reflist, "_is_public", lambda a: a == "127.0.0.1")
    running = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{running.server_port}"
    running.shutdown()


def test_a_redirect_to_a_private_address_is_refused(server):
    assert reflist.fetch(f"{server}/ok")[2] == b"drip "
    with pytest.raises((reflist.RefusedAddress, OSError), match="not a public address"):
        reflist.fetch(f"{server}/away")


def test_a_server_that_drips_is_left(server, monkeypatch):
    monkeypatch.setattr(reflist, "DEADLINE", 0.2)
    with pytest.raises(TimeoutError):
        reflist.fetch(f"{server}/slow")


# ------------------------------------------------------------------------------ pages


def test_the_index_and_the_ledger_of_books(tmp_path):
    data = tmp_path / "refs.jsonl"
    rows = [
        {"id": "a", "title": "Free | bread", "authors": "A", "year": 1900, "type": "book", "url": "https://e.org/a", "open_url": "https://e.org/a", "good_for": "a start"},
        {"id": "b", "title": "Paid bread", "authors": "B", "year": "2020", "type": "book", "url": "https://e.org/b", "price": "£9", "price_url": "https://e.org/p", "price_seen": "2026-01-01"},
        {"id": "c", "title": "Paper", "year": 2021, "type": "trial", "url": "https://e.org/c", "topics": ["salt"], "found": {"reach": "text", "reach_url": "https://e.org/c.pdf", "checked": "2026-01-02"}},
    ]
    write_jsonl(data, rows)
    topics = tmp_path / "topics.json"
    topics.write_text('{"salt": "Salt"}', encoding="utf-8")
    reference_index(str(data), out=str(tmp_path / "index.md"), topics=str(topics))
    index = (tmp_path / "index.md").read_text(encoding="utf-8")
    assert index.index("## Salt") < index.index("## Other works")
    assert "[text](https://e.org/c.pdf)" in index and "Free / bread" in index
    reference_index(str(data), out=str(tmp_path / "books.md"), books=True)
    books = (tmp_path / "books.md").read_text(encoding="utf-8")
    assert books.index("Free to read") < books.index("Not free")
    assert "[£9](https://e.org/p), 2026-01-01" in books and "Paper" not in books


def test_nothing_collected_is_a_clear_error(tmp_path):
    with pytest.raises(ExpertsmithError, match="collect-references"):
        check_references(str(tmp_path / "none.jsonl"))


def test_records_keep_unknown_fields(data):
    write_in(data, SALT, shelf="top")
    reflist.check(data, fetch=web({}), registry=nothing)
    assert json.loads(data.read_text(encoding="utf-8").splitlines()[0])["shelf"] == "top"


# ------------------------------------------------------------------------------ what a second review found


def test_replacing_a_file_leaves_links_and_special_files_what_they_are(tmp_path):
    real = write_text(tmp_path / "real.txt", "old")
    link = tmp_path / "link.txt"
    link.symlink_to(real)
    replace_text(link, "new")
    assert link.is_symlink() and real.read_text(encoding="utf-8") == "new"
    replace_text(Path(os.devnull), "x")
    assert not Path(os.devnull).is_file()


def test_an_address_that_holds_a_doi_is_kept_as_written():
    url = "https://www.frontiersin.org/articles/10.3389/fpsyg.2017.00001/full"
    assert reflist.parse_entry(f"[1] Baker A. Salt. 2017. {url}")["url"] == url


@pytest.mark.parametrize("broken", ["", '{"id": "x"', None])
def test_a_check_never_writes_over_a_file_that_lost_its_records(data, broken):

    def registry(record, *, fetch):
        data.unlink() if broken is None else write_text(data, broken)
        return {}

    with pytest.raises(ExpertsmithError, match="found"):
        reflist.check(data, fetch=web({}), registry=registry, workers=1)
    assert (data.read_text(encoding="utf-8") if data.exists() else None) == broken
    beside = data.with_name(data.name + ".found")
    assert {r["found"]["reach"] for r in base.read_jsonl(beside)} == {"dead"}


def test_a_row_without_id_written_by_hand_is_no_trouble(data):
    with data.open("a", encoding="utf-8") as f:
        f.write('{"title": "Rolls", "url": "https://e.org/rolls"}\n')
    reflist.check(data, fetch=web({}), registry=lambda r, *, fetch: {})
    assert any(r.get("title") == "Rolls" and r["found"]["reach"] == "dead" for r in by_id(data).values())


def test_a_silent_registry_does_not_stop_the_check_and_failures_move_on(data):
    def silent(record, *, fetch):
        raise OSError("no route")

    result = reflist.check(data, fetch=web({}), registry=silent)
    assert result["checked"] == result["registry_silent"] > 0 and not result["failed"]

    def broken(record, *, fetch):
        raise KeyError("x")

    again = {**{r["id"]: r for r in by_id(data).values()}}
    base.write_jsonl(data, [{k: v for k, v in r.items() if k != "found"} for r in again.values()])
    first = reflist.check(data, fetch=web({}), registry=broken, limit=1)["failed"]
    second = reflist.check(data, fetch=web({}), registry=broken, limit=1)["failed"]
    assert first and second and first.keys() != second.keys()


def test_a_long_web_page_about_a_book_is_not_its_text():
    record = {"id": "x", "type": "book", "title": "Rolls", "url": "https://shop.org/rolls"}
    long = {"https://shop.org/rolls": (200, "text/html", WORDS), "https://free.org/rolls": (200, "text/html", WORDS)}
    assert reflist.check_one(record, fetch=web(long), registry=nothing)["reach"] == "page"
    free = {**record, "open_url": "https://free.org/rolls"}
    found = reflist.check_one(free, fetch=web(long), registry=nothing)
    assert (found["reach"], found["reach_url"]) == ("text", "https://free.org/rolls")


@pytest.mark.parametrize("heading", [b"Reference list", b"Notes", b"References"])
def test_a_list_of_books_is_not_prose(heading):
    entry = b"<li>Baker, Anna. 2001. A long enough title on salt, yeast and flour. Oxford University Press.</li>"
    page = b"<li>References</li><p>" + b"word " * 200 + b"</p><h2>" + heading + b"</h2>" + entry * 130
    assert reflist.judge(200, "text/html", page) == "page"


def cite(folder, name, *entries):
    listed = "\n".join(f"[{n}] {e}" for n, e in enumerate(entries, 1))
    return write_text(folder / name, f"# Page\n\nIt helps [1].\n\n## REFERENCES\n\n{listed}\n")


def annotate(data, **fields):
    base.write_jsonl(data, [{**r, **fields} for r in base.read_jsonl(data)])


def test_notes_go_only_to_the_same_work(tmp_path):
    data = tmp_path / "refs.jsonl"
    old = "[Introduction — Baker A. 1990](https://e.org/a)"
    reflist.collect([cite(tmp_path, "p.md", old)], data)
    annotate(data, good_for="bread")
    reflist.collect([cite(tmp_path, "p.md", "[Introduction — Miller B. 2020](https://e.org/b)")], data)
    records = [reflist.view(r) for r in by_id(data).values()]
    assert {r["url"]: r.get("good_for") for r in records if r["cited_in"]} == {"https://e.org/b": None}
    assert [r["good_for"] for r in by_id(data).values() if reflist.is_retired(r)] == ["bread"]


def test_an_heir_keeps_its_own_address(tmp_path):
    data = tmp_path / "refs.jsonl"
    reflist.collect([cite(tmp_path, "p.md", "[Salt — Baker A. 1990](https://e.org/dead)")], data)
    annotate(data, good_for="bread", url="https://e.org/dead")
    reflist.collect([cite(tmp_path, "p.md", "[Salt — Baker A. 1990](https://e.org/live)")], data)
    (record,) = map(reflist.view, by_id(data).values())
    assert (record["url"], record["good_for"]) == ("https://e.org/live", "bread")


def test_joined_lists_and_whole_folders_forget_what_is_gone(tmp_path):
    bundle, joined = tmp_path / "bundle.jsonl", tmp_path / "joined.jsonl"
    entry = "[Salt — Baker A. 1990](https://e.org/salt)"
    reflist.collect([cite(tmp_path, "p.md", entry)], bundle)
    annotate(bundle, good_for="old")
    with pytest.raises(ExpertsmithError, match="prefix"):
        reflist.collect([bundle], joined)
    reflist.collect([bundle], joined, prefix="b/")
    annotate(bundle, good_for="new")
    reflist.collect([bundle], joined, prefix="b/")
    assert [r["good_for"] for r in by_id(joined).values()] == ["new"]
    reflist.collect([cite(tmp_path, "q.md", entry)], bundle, whole=True)
    reflist.collect([bundle], joined, prefix="b/")
    (record,) = map(reflist.view, by_id(joined).values())
    assert record["cited_in"] == ["b/q"]


def test_a_title_that_starts_with_sources_is_no_reference_section(tmp_path):
    page = write_text(tmp_path / "p.md", "# Sources of error in baking\n\n1. Weigh the flour.\n")
    assert reflist.collect([page], tmp_path / "refs.jsonl")["works"] == 0


@pytest.mark.parametrize(
    "title, is_label",
    [
        ("Baker 2019", True),
        ("Baker, Miller & Cook 2019", True),
        ("van Baker et al. (2019)", True),
        ("World Energy Outlook 2019", False),
        ("Baker A. Salt and bread, 2019", False),
    ],
)
def test_what_is_a_label_and_not_a_title(title, is_label):
    assert bool(reflist._AUTHOR_YEAR.match(title)) == is_label


def test_one_common_word_does_not_make_two_titles_the_same():
    assert not reflist.same_title("Memory: a contribution to experimental psychology", "Working memory in chess")


def test_an_odd_copy_in_the_registry_is_no_problem_of_the_record():
    record = {"id": "x", "title": "Rolls", "url": "https://e.org/rolls"}
    found = reflist.check_one(record, fetch=web({}), registry=holds(copies=["ftp://e.org/rolls"]))
    assert "ftp" not in found.get("problem", "")


def test_behind_a_proxy_private_targets_are_refused_too(monkeypatch):
    monkeypatch.setattr(reflist, "_proxies", lambda: frozenset({"proxy.org"}))
    with pytest.raises(reflist.RefusedAddress):
        reflist.fetch("http://169.254.169.254/latest/meta-data/")


def test_slow_headers_are_cut_at_the_deadline(monkeypatch):
    server = socket.create_server(("127.0.0.1", 0))

    def drip():
        connection, _ = server.accept()
        try:
            connection.sendall(b"HTTP/1.1 200 OK\r\n")
            for n in range(100):
                connection.sendall(b"X-%d: a\r\n" % n)
                real_sleep(0.1)
        except OSError:
            pass

    threading.Thread(target=drip, daemon=True).start()
    monkeypatch.setattr(reflist, "DEADLINE", 0.5)
    monkeypatch.setattr(reflist, "_is_public", lambda address: True)
    begun = time.monotonic()
    with pytest.raises(TimeoutError):
        reflist.fetch(f"http://127.0.0.1:{server.getsockname()[1]}/")
    assert time.monotonic() - begun < 5
    server.close()


@pytest.mark.parametrize("body", [b"2001/" * 40_000, b"<nav>" * 40_000 + b"</svg>" * 40_000])
def test_odd_pages_are_read_in_reasonable_time(body):
    begun = time.monotonic()
    reflist.judge(200, "text/html", body)
    assert time.monotonic() - begun < 3


def test_a_book_found_free_at_its_own_address_is_under_free():
    found = {"reach": "text", "reach_url": "https://e.org/b", "open": True, "checked": "2020-01-01"}
    record = {"id": "x", "type": "book", "title": "Rolls", "url": "https://e.org/b", "cited": {"p": {}}, "found": found}
    assert "Not free" not in reflist.render_books([record], title="Books")


@pytest.mark.parametrize(
    "title, problem",
    [
        ("Baker A, et al. Slow rising of rye dough. J Bread. 2019", False),
        ("doi:10.1000/salt", False),
        ("doi.org", False),
        ("link", False),
        ("Baker A. A meta-analysis of the effects of salt. 2019", True),
    ],
)
def test_a_shortened_title_or_an_address_for_a_title_is_no_problem(title, problem):
    registered = "A meta-analysis of the effects of slow rising of rye dough in cold kitchens on the crumb and the crust"
    assert bool(reflist._title_problem({"title": title}, registered)) == problem
