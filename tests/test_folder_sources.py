"""A folder of articles goes in when it is not perfect: what no reader takes is passed over and said."""

import pytest

from expertsmith.base import ExpertsmithError
from expertsmith.tools import add, build

LONG = "A very long title about the slow fermentation of rye dough"


def _papers(folder, *names):
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / f"{name}.md").write_text(f"# {name}\n\nOn {name}.\n", encoding="utf-8")
    return folder


def test_a_folder_added_with_one_title_gives_each_file_its_own_source(tmp_path):
    out = tmp_path / "b"
    build(str(_papers(tmp_path / "first", "start")), out=str(out))
    added = add(str(out), str(_papers(tmp_path / "papers", "one", "two")), title="Rye", source_id="rye")["added"]
    assert len(added) == len(set(added)) == 2


def test_a_file_no_reader_takes_is_passed_over_and_named(tmp_path):
    papers = _papers(tmp_path / "papers", "one", "two")
    (papers / "cover.jpg").write_bytes(b"\xff\xd8\xff\xe0 not really an image")
    done = build(str(papers), out=str(tmp_path / "b"))
    assert len(done["sources"]) == 2
    assert [s["file"] for s in done["skipped"]] == ["cover.jpg"]
    added = add(str(tmp_path / "b"), str(papers))  # (again: the two articles are there)
    assert [s["file"] for s in added["skipped"]] == ["cover.jpg"]


def test_titles_alike_in_their_first_letters_get_ids_of_their_own(tmp_path):
    papers = _papers(tmp_path / "papers", f"{LONG} in winter", f"{LONG} in summer")
    done = build(str(papers), out=str(tmp_path / "b"))
    assert len(done["sources"]) == len(set(done["sources"])) == 2


def test_one_file_that_cannot_be_read_is_still_an_error(tmp_path):
    cover = tmp_path / "cover.jpg"
    cover.write_bytes(b"\xff\xd8\xff\xe0 not really an image")
    with pytest.raises(ExpertsmithError):
        build(str(cover), out=str(tmp_path / "b"))


def test_a_folder_of_nothing_readable_is_an_error(tmp_path):
    (tmp_path / "pics").mkdir()
    (tmp_path / "pics" / "cover.jpg").write_bytes(b"\xff\xd8\xff\xe0 x")
    with pytest.raises(ExpertsmithError, match="cover.jpg"):
        build(str(tmp_path / "pics"), out=str(tmp_path / "b"))
