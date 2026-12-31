"""The ledger of ideas from other people's skills: checked, shown, and compared. No network."""

import pytest

from expertsmith import base, idea_ledger, idealist
from expertsmith.base import ExpertsmithError, write_jsonl

SKILL = {
    "platform": "a directory",
    "url": "https://github.com/a/b/blob/main/bread/SKILL.md",
    "name": "bread",
    "licence": "MIT",
    "read": "whole",
    "seen": "2026-01-02",
    "good": "short",
    "weak": "no sources",
}
TAKEN = {
    **SKILL,
    "idea": "Ask for the flour | before the recipe",
    "used_in": "skills/dough",
}
STILL = {
    **SKILL,
    "url": "https://example.org/rye",
    "name": "rye",
    "idea": "Weigh the water",
}
NOTHING = {
    **SKILL,
    "url": "https://example.org/list",
    "name": "x",
    "read": "listing",
    "rejected": "a list of tips",
}


def test_the_page_keeps_used_open_and_rejected_apart(tmp_path):
    data, page = tmp_path / "ideas.jsonl", tmp_path / "ideas.md"
    write_jsonl(data, [TAKEN, STILL, NOTHING])
    done = idea_ledger(str(data), out=str(page), intro="Read as text.")
    counts = (done["skills"], done["read_whole"], done["ideas"], done["used"])
    assert counts == (3, 2, 2, 1)
    used, rest = page.read_text(encoding="utf-8").split("## Ideas not used yet")
    still, nothing = rest.split("## Looked at, nothing taken")
    assert "Ask for the flour / before the recipe | skills/dough" in used
    assert "Weigh the water" in still and "no sources" in still
    assert "a list of tips" in nothing


@pytest.mark.parametrize(
    "wrong, said",
    [
        ({"read": "skimmed"}, "'read' is 'skimmed'"),
        ({"url": ""}, "no url"),
        ({"idea": ""}, "neither an idea nor a reason"),
        ({"url": STILL["url"]}, "the same address as line 1"),
    ],
)
def test_a_wrong_ledger_is_refused_by_line(tmp_path, wrong, said):
    data = tmp_path / "ideas.jsonl"
    write_jsonl(data, [STILL, {**TAKEN, **wrong}])
    with pytest.raises(ExpertsmithError, match=said):
        idea_ledger(str(data), out=str(tmp_path / "ideas.md"))


def test_a_copied_sentence_is_found_and_what_did_not_open_is_named(tmp_path):
    data, ours = tmp_path / "ideas.jsonl", tmp_path / "ours"
    write_jsonl(data, [TAKEN, STILL, NOTHING])
    copied = "Let the dough rest until it has doubled in size."
    base.write_text(ours / "SKILL.md", f"# Dough\n\nWeigh first. {copied}\n")
    asked = []

    def fetch(url):
        asked.append(url)
        if "rye" in url:
            return 404, "text/html", b""
        theirs = b"Preheat. *Let the dough*\nrest until it has doubled in size!"
        return 200, "text/plain", theirs

    found = idealist.compare(data, [ours], fetch=fetch)
    assert asked[0] == "https://raw.githubusercontent.com/a/b/main/bread/SKILL.md"
    assert len(asked) == 2, "what was seen only in a listing has no text to compare"
    assert found["not_opened"] == [STILL["url"]]
    shared = [each["words"] for each in found["shared"]]
    assert shared == ["let the dough rest until it has doubled in size"]


def test_a_work_cited_by_both_is_no_copy(tmp_path):
    data, ours = tmp_path / "ideas.jsonl", tmp_path / "ours"
    write_jsonl(data, [TAKEN])
    title = "On the slow rise of rye dough in a cold kitchen"
    link = "https://example.org/on/the/slow/rise/of/rye/dough/in/winter"
    base.write_text(ours / "page.md", f"Rye is slow [1].\n\n[1] [{title}]({link})\n")

    def fetch(url):
        return 200, "text/plain", f"Read {title}, {link}".encode()

    assert idealist.compare(data, [ours], fetch=fetch)["shared"] == []
