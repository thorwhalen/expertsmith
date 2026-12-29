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
    with pytest.raises(ExpertsmithError, match="cover.jpg.*one.md.*of that id already"):
        add(str(tmp_path / "b"), str(papers))  # again: nothing new, nothing doubled


def test_a_folder_added_again_doubles_nothing(tmp_path):
    out = tmp_path / "b"
    build(str(_papers(tmp_path / "first", "start")), out=str(out))
    papers = _papers(tmp_path / "papers", "one", "two")
    assert add(str(out), str(papers))["added"] == ["one", "two"]
    _papers(papers, "three")
    again = add(str(out), str(papers))
    assert again["added"] == ["three"] and len(again["skipped"]) == 2


@pytest.mark.parametrize("name", ["notes.tex", "data.csv", "README"])
def test_text_of_any_kind_is_still_read(tmp_path, name):
    (tmp_path / name).write_text("# Notes\n\nSome words on rye.\n", encoding="utf-8")
    assert build(str(tmp_path / name), out=str(tmp_path / "b"))["sources"]


def test_an_empty_folder_beside_a_file_is_no_trouble(tmp_path):
    (tmp_path / "empty").mkdir()
    one = _papers(tmp_path / "papers", "one") / "one.md"
    from expertsmith.ingest import sources_to_read

    assert sources_to_read([tmp_path / "empty", one])[0] == [one]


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
