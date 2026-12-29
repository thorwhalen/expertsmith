"""Bundle-wide work is recorded at the level and for the sources it was done for; a facet asked for runs."""

import json
from pathlib import Path

import pytest

from expertsmith import depth
from expertsmith.base import AUTHOR_FILE, EXAM_DIR, EXAM_FILE, LITERATURE_FILE, PACKAGES_FILE
from expertsmith.tools import add, build, deepen, merge, plan

BOOK = Path(__file__).parent / "sample_book.md"
WRITES = {
    "persona": AUTHOR_FILE,
    "literature": LITERATURE_FILE,
    "packages": PACKAGES_FILE,
    "exam": f"{EXAM_DIR}/{EXAM_FILE}",
    "topics": "topics/one.md",
}


def _executor(briefs, *, bundle, workers):
    """Write each bundle-wide facet's output, as an agent would; a new text each run."""
    for brief in briefs:
        path = bundle.root / WRITES[brief["task"]["facet"]]
        path.parent.mkdir(parents=True, exist_ok=True)
        said = {"task": brief["task"]["id"], "n": len(list(bundle.root.rglob("*")))}
        path.write_text(json.dumps(said) + "\n" if path.suffix == ".jsonl" else f"# {said}\n", encoding="utf-8")
    return [{"task": b["task"]["id"], "returncode": 0, "reply": "ok"} for b in briefs]


@pytest.fixture
def bundle(tmp_path):
    out = tmp_path / "b"
    build(str(BOOK), out=str(out), title="Convex Notes")
    return str(out)


def _left(bundle):
    return sorted((t["facet"], t["scope"], t["level"]) for t in plan(bundle)["tasks"])


def test_bundle_wide_work_at_depth_deep_is_done_once(bundle):
    deepen(bundle, depth="deep", facets="persona,topics,literature,exam,packages", executor=_executor)
    assert _left(bundle) == []


def test_what_was_done_at_medium_is_recorded_again_at_deep(bundle):
    deepen(bundle, depth="medium", facets="persona", executor=_executor)
    assert _left(bundle) == []
    deepen(bundle, depth="deep", facets="persona", executor=_executor)
    assert _left(bundle) == []


def test_a_new_source_is_not_taken_as_done_by_work_from_before_it(bundle, tmp_path):
    deepen(bundle, depth="medium", facets="persona,literature", executor=_executor)
    assert _left(bundle) == []
    more = tmp_path / "more.md"
    more.write_text("# Duality\n\nEvery convex problem has a dual.\n", encoding="utf-8")
    add(bundle, str(more), title="More Notes")
    merge(bundle)
    left = {(facet, scope) for facet, scope, _ in _left(bundle)}
    assert ("persona", "bundle") in left and ("literature", "more-notes") in left


@pytest.mark.parametrize("preset, facet, level", [("medium-deep", "topics", 4), ("light", "positions", 2)])
def test_a_facet_asked_for_runs_at_its_own_level(preset, facet, level):
    wanted = depth.target(preset, [f"+{facet}"])
    assert wanted["raised"] == {facet: level} and facet in wanted["facets"]


@pytest.mark.parametrize("preset, facet, level", [("medium-deep", "topics", 4), ("light", "positions", 2)])
def test_a_facet_asked_for_is_planned(bundle, preset, facet, level):
    tasks = plan(bundle, depth=preset, facets=f"+{facet}")["tasks"]
    assert {t["level"] for t in tasks if t["facet"] == facet} == {level}


def test_a_task_that_failed_is_not_recorded_whatever_it_wrote(bundle, tmp_path):
    more = tmp_path / "more.md"
    more.write_text("# Duality\n\nEvery convex problem has a dual.\n", encoding="utf-8")
    add(bundle, str(more), title="More Notes")

    def half(briefs, *, bundle, workers):  # literature of the first source and persona write, then fail
        done = _executor(briefs[:1], bundle=bundle, workers=workers)
        return done + [{"task": b["task"]["id"], "returncode": 1, "reply": "no"} for b in briefs[1:]]

    def failing(briefs, *, bundle, workers):
        _executor(briefs, bundle=bundle, workers=workers)
        return [{"task": b["task"]["id"], "returncode": 1, "reply": "no"} for b in briefs]

    deepen(bundle, depth="medium", facets="literature", executor=half)
    assert len([t for t in plan(bundle)["tasks"] if t["facet"] == "literature"]) == 1
    deepen(bundle, depth="medium", facets="persona", executor=failing)
    assert [t["facet"] for t in plan(bundle)["tasks"]] == ["persona"]
