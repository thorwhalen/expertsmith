# SPDX-License-Identifier: MIT
"""Read a source into parts: the ``reader`` seam and its default, built on ``dn``.

A **reader** is any callable ``path -> list of dn.Section``: the source's text as
Markdown, cut into addressable parts in reading order, each with a ``seq``, a
title, its heading path and a locator (pages for a PDF, lines for Markdown). The
default, :func:`dflt_reader`, uses ``dn``:

- a PDF is cut at its bookmarks (``dn.pdf_sections``); with none, its text is
  converted page by page (``dn.pdf_to_markdown``) and cut at the page headings;
- an EPUB is cut at its own table of contents (``dn.ebook_sections``);
- other ebooks, HTML, Word and notebooks are converted by ``dn`` and cut at their
  headings;
- Markdown and plain text are cut at their headings.

To keep formulas from a PDF, pass a reader that reads math (a structured source,
Docling with formula enrichment, or a vision model on flagged pages): see the
ingestion research in ``docs/research/``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from expertsmith.anchors import locator  # noqa: F401  (re-exported for readers)
from expertsmith.base import ExpertsmithError

Reader = Callable[[Path], list]

MARKDOWN_SUFFIXES = {".md", ".markdown", ".txt", ".rst"}
DFLT_MAX_LEVEL = 3


def dflt_reader(path, *, max_level: int = DFLT_MAX_LEVEL) -> list:
    """The parts of the source at ``path``, as ``dn.Section`` records.

    >>> import tempfile, pathlib
    >>> p = pathlib.Path(tempfile.mkdtemp()) / 'g.md'
    >>> _ = p.write_text('# Guide\\nIntro.\\n## Setup\\nInstall it.\\n')
    >>> [(s.seq, s.title) for s in dflt_reader(p)]
    [(0, 'Guide'), (1, 'Setup')]
    """
    import dn

    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in MARKDOWN_SUFFIXES:
        return _non_empty(
            dn.markdown_sections(path.read_text(encoding="utf-8"), max_level=max_level),
            path,
        )
    if suffix == ".pdf":
        try:
            return _non_empty(dn.pdf_sections(path, max_level=max_level), path)
        except ValueError:  # no bookmarks: one part per page
            markdown = dn.pdf_to_markdown(path.read_bytes(), md_inner_file_header="#")
            return _non_empty(dn.markdown_sections(markdown, max_level=1), path)
    if suffix == ".epub":
        return _non_empty(dn.ebook_sections(path, max_level=max_level), path)
    if not takes(path):
        raise ExpertsmithError(
            f"No reader takes {path.name}: convert it (to .md, .pdf, .epub) or pass a reader that does."
        )
    try:
        markdown = dn.bytes_to_markdown(path.read_bytes(), suffix.lstrip("."))
    except Exception as e:  # dn raises various errors for formats it cannot read
        raise ExpertsmithError(
            f"Could not convert {path.name} to Markdown ({e}). Convert it yourself "
            "(to .md) or pass a reader that handles it."
        ) from e
    return _non_empty(dn.markdown_sections(markdown, max_level=max_level), path)


def _non_empty(sections: list, path: Path) -> list:
    kept = [s for s in sections if s.text.strip() or s.title.strip()]
    if not kept:
        raise ExpertsmithError(
            f"No text could be read from {path.name}. If it is a scan, install "
            "dn's OCR extra (`pip install 'dn[ocr]'`) or pass a reader that OCRs it."
        )
    return kept


#: Kinds of file that hold no text to read: pictures, archives, sound and video.
NOT_TEXT = frozenset(
    "jpg jpeg png gif webp tif tiff bmp heic heif avif ico svg psd raw "
    "zip gz tgz bz2 xz 7z rar tar "
    "mp3 wav flac ogg m4a aac mp4 mov avi mkv webm".split()
)


def takes(path) -> bool:
    """Whether :func:`dflt_reader` reads a file of this kind: any but :data:`NOT_TEXT`, by its ending.

    >>> takes('notes.md'), takes('paper.PDF'), takes('notes.tex'), takes('README'), takes('cover.JPG')
    (True, True, True, True, False)
    """
    return Path(path).suffix.lower().lstrip(".") not in NOT_TEXT


def sources_to_read(sources, *, reader: Callable | None = None) -> tuple:
    """``(files, passed, of_folders)``: :func:`expand_sources`, less what no reader takes in a folder.

    ``passed`` names each file of a folder that the default reader does not read (``file``,
    ``why``); a file named on its own is always tried. ``of_folders`` are the files that came
    from a folder: one of them that cannot be read is passed over, where a file named on its
    own is an error. With another ``reader``, it decides what it takes.
    """
    files, passed, of_folders = [], [], set()
    for item in [sources] if isinstance(sources, (str, Path)) else sources:
        path = Path(item).expanduser()
        if not path.is_dir():
            files += expand_sources(path)
            continue
        for f in sorted(
            p for p in path.iterdir() if p.is_file() and not p.name.startswith(".")
        ):
            if reader is None and not takes(f):
                passed.append(
                    {
                        "file": f.name,
                        "why": f"no reader takes {f.suffix or 'files without an ending'}",
                    }
                )
            else:
                files.append(f)
                of_folders.add(f)
    if not files:
        raise ExpertsmithError(
            f"Nothing in {sources} can be read: "
            + "; ".join(f"{p['file']} ({p['why']})" for p in passed)
            + ". Convert them (to .md, .pdf, .epub), or pass a reader that takes them."
        )
    return files, passed, of_folders


def expand_sources(sources) -> list:
    """The files a list of paths names: a folder stands for its readable files.

    A folder of articles becomes one source per file, in name order.
    """
    out = []
    for item in [sources] if isinstance(sources, (str, Path)) else sources:
        path = Path(item).expanduser()
        if path.is_dir():
            out += sorted(
                p for p in path.iterdir() if p.is_file() and not p.name.startswith(".")
            )
        elif path.is_file():
            out.append(path)
        else:
            raise ExpertsmithError(f"No such file or folder: {item}")
    if not out:
        raise ExpertsmithError(f"No files found in {sources}.")
    return out


def part_record(section) -> dict:
    """The manifest's record of one part (everything but its text)."""
    record = {
        "seq": section.seq,
        "key": section.key,
        "title": section.title,
        "level": section.level,
        "path": list(section.path),
    }
    if section.page_start is not None:
        record["pages"] = _span(
            section.label_start or section.page_start,
            section.label_end or section.page_end,
        )
    elif section.line_start is not None:
        record["lines"] = _span(section.line_start, section.line_end)
    return record


def _span(start, end) -> str:
    """``'12-14'``, or ``'12'`` when the span is one unit.

    >>> _span(3, 3), _span('ix', 'xi')
    ('3', 'ix-xi')
    """
    return str(start) if end in (None, start) else f"{start}-{end}"


def locator(part: dict) -> str:
    """What follows the section number in an anchor: ``p.12-14``, ``l.3-9`` or nothing.

    >>> locator({'pages': '12-14'}), locator({'lines': '3'}), locator({})
    ('p.12-14', 'l.3', '')
    """
    if part.get("pages"):
        return f"p.{part['pages']}"
    if part.get("lines"):
        return f"l.{part['lines']}"
    return ""
