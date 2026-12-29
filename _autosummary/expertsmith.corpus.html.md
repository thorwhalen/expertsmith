# expertsmith.corpus

Put a source into a bundle: read it, store its parts, extract level 0, record it.

[`add_source()`](#expertsmith.corpus.add_source) is the deterministic half of a build: after it, the source is
searchable, citable and outlined, with lead-sentence gists, and every later layer
has text to anchor to.

### Functions

| [`add_source`](#expertsmith.corpus.add_source)(bundle, manifest, path, \*[, ...])   | Read `path` into `bundle` as a source; returns its id.   |
|--------------------------------------------------------------------------------------------------|----------------------------------------------------------|
| [`new_manifest`](#expertsmith.corpus.new_manifest)(\*, title, slug[, author, ...])    | An empty manifest.                                       |

### Exceptions

| [`Taken`](#expertsmith.corpus.Taken)      | A source id that the bundle has already.   |
|-------------------------------------------------------------|--------------------------------------------|
| [`Unreadable`](#expertsmith.corpus.Unreadable) | A source file that its reader cannot read. |

### *exception* expertsmith.corpus.Taken

Bases: [`ExpertsmithError`](expertsmith.base.html.md#expertsmith.base.ExpertsmithError)

A source id that the bundle has already.

### *exception* expertsmith.corpus.Unreadable

Bases: [`ExpertsmithError`](expertsmith.base.html.md#expertsmith.base.ExpertsmithError)

A source file that its reader cannot read.

### expertsmith.corpus.add_source(bundle, manifest, path, `*`, source_id=None, title='', authors='', year='', edition='', identifier='', rights='unknown', reader=None, numbered=())

Read `path` into `bundle` as a source; returns its id. Mutates `manifest`.

[`Unreadable`](#expertsmith.corpus.Unreadable) when the reader cannot read it; nothing is written then. An id among
`numbered` (those of sources added with it, from one folder) is followed by a number
(`-2`, `-3`, …); one of a source the bundle had before is refused.

Writes `corpus/<id>/text/<key>.md` per part, `map.md` and `map.json`,
`extract/{formulas,blocks,references}.jsonl` and the lead `gists.md`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.corpus.new_manifest(`*`, title, slug, author='', voice='reported', scope='')

An empty manifest.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
