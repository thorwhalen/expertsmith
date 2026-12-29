# expertsmith.ingest

Read a source into parts: the `reader` seam and its default, built on `dn`.

A **reader** is any callable `path -> list of dn.Section`: the source’s text as
Markdown, cut into addressable parts in reading order, each with a `seq`, a
title, its heading path and a locator (pages for a PDF, lines for Markdown). The
default, [`dflt_reader()`](#expertsmith.ingest.dflt_reader), uses `dn`:

- a PDF is cut at its bookmarks (`dn.pdf_sections`); with none, its text is
  converted page by page (`dn.pdf_to_markdown`) and cut at the page headings;
- an EPUB is cut at its own table of contents (`dn.ebook_sections`);
- other ebooks, HTML, Word and notebooks are converted by `dn` and cut at their
  headings;
- Markdown and plain text are cut at their headings.

To keep formulas from a PDF, pass a reader that reads math (a structured source,
Docling with formula enrichment, or a vision model on flagged pages): see the
ingestion research in `docs/research/`.

### Module Attributes

| [`NOT_TEXT`](#expertsmith.ingest.NOT_TEXT)   | pictures, archives, sound and video.   |
|-------------------------------------------------------------|----------------------------------------|

### Functions

| [`dflt_reader`](#expertsmith.ingest.dflt_reader)(path, \*[, max_level])     | The parts of the source at `path`, as `dn.Section` records.                                                                                                                         |
|-----------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`expand_sources`](#expertsmith.ingest.expand_sources)(sources)                | The files a list of paths names: a folder stands for its readable files.                                                                                                            |
| [`locator`](#expertsmith.ingest.locator)(part)                          | What follows the section number in an anchor: `p.12-14`, `l.3-9` or nothing.                                                                                                        |
| [`part_record`](#expertsmith.ingest.part_record)(section)                   | The manifest's record of one part (everything but its text).                                                                                                                        |
| [`sources_to_read`](#expertsmith.ingest.sources_to_read)(sources, \*[, reader]) | `(files, passed, of_folders)`: [`expand_sources()`](#expertsmith.ingest.expand_sources), less what no reader takes in a folder.                                            |
| [`takes`](#expertsmith.ingest.takes)(path)                            | Whether [`dflt_reader()`](#expertsmith.ingest.dflt_reader) reads a file of this kind: any but [`NOT_TEXT`](#expertsmith.ingest.NOT_TEXT), by its ending. |

### expertsmith.ingest.NOT_TEXT *= frozenset({'7z', 'aac', 'avi', 'avif', 'bmp', 'bz2', 'flac', 'gif', 'gz', 'heic', 'heif', 'ico', 'jpeg', 'jpg', 'm4a', 'mkv', 'mov', 'mp3', 'mp4', 'ogg', 'png', 'psd', 'rar', 'raw', 'svg', 'tar', 'tgz', 'tif', 'tiff', 'wav', 'webm', 'webp', 'xz', 'zip'})*

pictures, archives, sound and video.

* **Type:**
  Kinds of file that hold no text to read

### expertsmith.ingest.dflt_reader(path, `*`, max_level=3)

The parts of the source at `path`, as `dn.Section` records.

```pycon
>>> import tempfile, pathlib
>>> p = pathlib.Path(tempfile.mkdtemp()) / 'g.md'
>>> _ = p.write_text('# Guide\nIntro.\n## Setup\nInstall it.\n')
>>> [(s.seq, s.title) for s in dflt_reader(p)]
[(0, 'Guide'), (1, 'Setup')]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### expertsmith.ingest.expand_sources(sources)

The files a list of paths names: a folder stands for its readable files.

A folder of articles becomes one source per file, in name order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)

### expertsmith.ingest.locator(part)

What follows the section number in an anchor: `p.12-14`, `l.3-9` or nothing.

```pycon
>>> locator({'pages': '12-14'}), locator({'lines': '3'}), locator({})
('p.12-14', 'l.3', '')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.ingest.part_record(section)

The manifest’s record of one part (everything but its text).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.ingest.sources_to_read(sources, `*`, reader=None)

`(files, passed, of_folders)`: [`expand_sources()`](#expertsmith.ingest.expand_sources), less what no reader takes in a folder.

`passed` names each file of a folder that the default reader does not read (`file`,
`why`); a file named on its own is always tried. `of_folders` are the files that came
from a folder: one of them that cannot be read is passed over, where a file named on its
own is an error. With another `reader`, it decides what it takes.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)

### expertsmith.ingest.takes(path)

Whether [`dflt_reader()`](#expertsmith.ingest.dflt_reader) reads a file of this kind: any but [`NOT_TEXT`](#expertsmith.ingest.NOT_TEXT), by its ending.

```pycon
>>> takes('notes.md'), takes('paper.PDF'), takes('notes.tex'), takes('README'), takes('cover.JPG')
(True, True, True, True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)
