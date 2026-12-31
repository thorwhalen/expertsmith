# expertsmith.reflist

A reference list kept as data: which work answers which question, and can an agent read it.

An expert that cites its sources should also send its reader to them. A bibliography in
prose does not say whether the address opens, whether the text is behind it, or what the work is
good for, and it goes stale in silence. Here the list is a JSON Lines file, one record per
work, and everything a person reads is generated from it:

1. [`collect()`](#expertsmith.reflist.collect): read the reference entries of Markdown pages into records, joined by DOI or
   address. What a person or an agent wrote in a record is never overwritten.
2. [`check()`](#expertsmith.reflist.check): open every address and note what came back ([`REACH`](#expertsmith.reflist.REACH)), with the
   date. For a DOI it asks OpenAlex for the registered title and for open copies.
3. [`render()`](#expertsmith.reflist.render): the index as a Markdown page; [`render_books()`](#expertsmith.reflist.render_books): the ledger of books, the free
   ones apart from the ones to buy or borrow.

A record keeps apart what comes from three places, so that none can erase another:

- at its top level, what somebody **wrote**: `good_for` (the question a reader would open it for), `type`,
  `topics`, `open_url`, and for a book `price`, `price_url`, `price_seen`, `against` (what a critic says),
  `owned`, `rank`. `title`, `authors`, `year`, `venue`, `url` and `doi` too, for a work no page cites;
- `cited`: `{page: what the entry on that page says, and the sentence that cites it}`, replaced by [`collect()`](#expertsmith.reflist.collect);
- `found`: what [`check()`](#expertsmith.reflist.check) saw, and when, replaced as a whole.

[`view()`](#expertsmith.reflist.view) flattens a record, the written values first. Nothing here logs in, pays, or asks a source of unlicensed copies:
only the addresses in the records and the open copies that the registry lists.

### Module Attributes

| [`REACH`](#expertsmith.reflist.REACH)         | What an agent finds at an address, best first.                                                                                   |
|----------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| [`WORK_TYPES`](#expertsmith.reflist.WORK_TYPES)    | The types [`guess_type()`](#expertsmith.reflist.guess_type) gives and the index sorts by; a record may have another. |
| [`MIN_WORDS`](#expertsmith.reflist.MIN_WORDS)     | Under this many words before its own reference list, a scholarly page is an abstract or a preview.                               |
| [`MIN_WORDS_WEB`](#expertsmith.reflist.MIN_WORDS_WEB) | The same for a page that is not a scholarly work (a blog post, a project page).                                                  |
| [`RESOLVERS`](#expertsmith.reflist.RESOLVERS)     | Hosts that only point elsewhere, or are made for programs.                                                                       |
| [`HIDES_PRIVATE`](#expertsmith.reflist.HIDES_PRIVATE) | Hosts that answer "not found" for what is private, so that nobody learns it exists.                                              |

### Functions

| [`check`](#expertsmith.reflist.check)(data, \*[, older_than_days, workers, ...])   | Check the records that are due, and write what was found into `data` as it goes.                     |
|-----------------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------------------|
| [`check_one`](#expertsmith.reflist.check_one)(record, \*[, fetch, registry])           | What is at the addresses of one work today: the `found` of its record.                               |
| [`citing_sentences`](#expertsmith.reflist.citing_sentences)(body)                             | The first sentence, or table row, that cites each number: what the work was used for.                |
| [`collect`](#expertsmith.reflist.collect)(pages, data, \*[, prefix, topic, whole])   | Add the references of Markdown pages, or of record files (`.jsonl`), to `data`.                      |
| [`fetch`](#expertsmith.reflist.fetch)(url)                                         | `(status, content type, body)` of a public address; an HTTP error is a status too.                   |
| [`guess_type`](#expertsmith.reflist.guess_type)(title[, registered])                    | The type of work, from its title and the type it is registered as; `""` when nothing says it.        |
| [`is_retired`](#expertsmith.reflist.is_retired)(record)                                 | Whether pages cited it once and none does now.                                                       |
| [`judge`](#expertsmith.reflist.judge)(status, kind, body, \*[, scholarly, ...])    | Which of [`REACH`](#expertsmith.reflist.REACH) an answer is.                        |
| [`openalex`](#expertsmith.reflist.openalex)(record, \*[, fetch])                      | What a registry holds on a work; this one asks OpenAlex, by DOI.                                     |
| [`parse_entry`](#expertsmith.reflist.parse_entry)(text)                                  | One bibliography entry as a record; what cannot be told apart stays in the title.                    |
| [`record_id`](#expertsmith.reflist.record_id)(record)                                  | What makes two records the same work: the DOI, else the address, else title and year.                |
| [`render`](#expertsmith.reflist.render)(records, \*, title[, intro, topics])        | The index page: a row per work, the ones to open first at the top of each topic.                     |
| [`render_books`](#expertsmith.reflist.render_books)(records, \*, title[, intro])          | The ledger of books: free ones with their link, then the ones to buy or borrow, then the owned.      |
| [`same_title`](#expertsmith.reflist.same_title)(registered, written)                    | Whether two titles name one work, a subtitle left out or not.                                        |
| [`view`](#expertsmith.reflist.view)(record)                                       | The record flattened: what somebody wrote, else what the citing pages say, else what was registered. |
| [`write_page`](#expertsmith.reflist.write_page)(data, out, \*, title[, intro, ...])     | Write the index, or with `books` the ledger of books, from the records in `data`.                    |

### Exceptions

| [`RefusedAddress`](#expertsmith.reflist.RefusedAddress)   | An address that is not opened: not http(s), or not on the public internet.   |
|-------------------------------------------------------------------|------------------------------------------------------------------------------|

### expertsmith.reflist.HIDES_PRIVATE *= frozenset({'gist.github.com', 'github.com', 'gitlab.com'})*

Hosts that answer “not found” for what is private, so that nobody learns it exists.

### expertsmith.reflist.MIN_WORDS *= 1800*

Under this many words before its own reference list, a scholarly page is an abstract or a preview.

### expertsmith.reflist.MIN_WORDS_WEB *= 150*

The same for a page that is not a scholarly work (a blog post, a project page).

### expertsmith.reflist.REACH *= {'blocked': "it refuses programs; a person's browser may open it", 'dead': 'nothing is there', 'page': 'it opens, but shows an abstract, a preview or a catalogue page', 'text': 'an agent can open it and read the text', 'unsure': 'no clear answer that day'}*

What an agent finds at an address, best first.

### expertsmith.reflist.RESOLVERS *= {'api.openalex.org': 6, 'doi.org': 8, 'dx.doi.org': 8}*

Hosts that only point elsewhere, or are made for programs.

### *exception* expertsmith.reflist.RefusedAddress

Bases: [`ValueError`](https://docs.python.org/3/builtins/exceptions.html#ValueError)

An address that is not opened: not http(s), or not on the public internet.

### expertsmith.reflist.WORK_TYPES *= ['meta-analysis', 'review', 'trial', 'study', 'book', 'chapter', 'report', 'web', 'critique']*

The types [`guess_type()`](#expertsmith.reflist.guess_type) gives and the index sorts by; a record may have another.

### expertsmith.reflist.check(data, \*, older_than_days=30, workers=12, limit=0, fetch=<function fetch>, registry=<function openalex>)

Check the records that are due, and write what was found into `data` as it goes.

`ok` is false when an address is dead or a DOI belongs to another work.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.check_one(record, \*, fetch=<function fetch>, registry=<function openalex>)

What is at the addresses of one work today: the `found` of its record.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.citing_sentences(body)

The first sentence, or table row, that cites each number: what the work was used for.

```pycon
>>> citing_sentences("Salt slows yeast [1]. Rye needs acid [2, 3].")[3]
'Rye needs acid.'
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.collect(pages, data, `*`, prefix='', topic='', whole=False)

Add the references of Markdown pages, or of record files (`.jsonl`), to `data`.

`pages` holds paths, or `(path, name)` pairs. Run it again after the pages change: what they say is read
anew, what somebody wrote stays. A work that no page cites any more is kept, marked by an empty `cited`,
and left out of the index and of the check’s verdict; when its address was corrected on a page, what was written
about it goes to the new record.

A record file may be the data of another expert’s list. It is the source for its works: what it says replaces what
an earlier join brought under the same `prefix`, which such a file needs.

* **Parameters:**
  * **prefix** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – Put before the names of the citing pages: tells apart the lists of several experts in one file.
  * **topic** ([`str`](https://docs.python.org/3/builtins/stdtypes.html#str)) – A topic for every work of these pages.
  * **whole** ([`bool`](https://docs.python.org/3/builtins/functions.html#bool)) – These pages are all there is under `prefix`: forget the citations by any other (renamed, deleted).
* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.fetch(url)

`(status, content type, body)` of a public address; an HTTP error is a status too.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`int`](https://docs.python.org/3/builtins/functions.html#int), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`bytes`](https://docs.python.org/3/builtins/stdtypes.html#bytes)]

### expertsmith.reflist.guess_type(title, registered='')

The type of work, from its title and the type it is registered as; `""` when nothing says it.

```pycon
>>> guess_type("Spacing: a meta-analysis", "article"), guess_type("On bread", "book"), guess_type("x")
('meta-analysis', 'book', '')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.reflist.is_retired(record)

Whether pages cited it once and none does now.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### expertsmith.reflist.judge(status, kind, body, `*`, scholarly=True, is_book=False)

Which of [`REACH`](#expertsmith.reflist.REACH) an answer is.

A mistake costs more one way: an agent told “text” that finds a preview may answer from
the preview, while one told “page” only looks for another copy. So doubt means “page”.

```pycon
>>> judge(404, "text/html", b""), judge(403, "text/html", b""), judge(503, "text/html", b"")
('dead', 'blocked', 'unsure')
>>> judge(200, "text/html", b"<p>" + b"word " * 5000 + b"</p>")
'text'
>>> judge(200, "text/html", b"<p>Buy this article</p><p>" + b"word " * 5000 + b"</p>")
'page'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.reflist.openalex(record, \*, fetch=<function fetch>)

What a registry holds on a work; this one asks OpenAlex, by DOI.

Another registry is a function of the same shape. It gets the flattened record ([`view()`](#expertsmith.reflist.view)) and answers with any of:
`title`, `type` (one of [`WORK_TYPES`](#expertsmith.reflist.WORK_TYPES), or `article`), `year`, `open` (true or false), and `copies` (addresses of
open, legal copies, best first). `{}` when it does not know the work or does not answer.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.parse_entry(text)

One bibliography entry as a record; what cannot be told apart stays in the title.

```pycon
>>> r = parse_entry("[On rising dough — Baker A, Miller B. J Bread, 2019;3:1-9](https://doi.org/10.1000/x1) (read)")
>>> r["title"], r["authors"], r["venue"], r["year"], r["doi"], r["mark"]
('On rising dough', 'Baker A, Miller B', 'J Bread', 2019, '10.1000/x1', 'read')
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.record_id(record)

What makes two records the same work: the DOI, else the address, else title and year.

```pycon
>>> record_id({"url": "https://www.example.org/a/"}), record_id({"title": "On Bread", "year": 1990})
('example.org/a', 'on bread 1990')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.reflist.render(records, `*`, title, intro='', topics=None)

The index page: a row per work, the ones to open first at the top of each topic.

* **Parameters:**
  **topics** ([`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict) | [`None`](https://docs.python.org/3/builtins/constants.html#None)) – `{topic or citing page: heading}`, in the order wanted; a work goes under the first that fits.
* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.reflist.render_books(records, `*`, title, intro='')

The ledger of books: free ones with their link, then the ones to buy or borrow, then the owned.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.reflist.same_title(registered, written)

Whether two titles name one work, a subtitle left out or not.

```pycon
>>> same_title("On rising dough: a study of <i>yeast</i>", "On Rising Dough"), same_title("On salt", "On rye bread")
(True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### expertsmith.reflist.view(record)

The record flattened: what somebody wrote, else what the citing pages say, else what was registered.

```pycon
>>> view({"id": "x", "cited": {"p": {"title": "Baker 2019", "year": 2019}}, "found": {"title": "On salt"}})["title"]
'On salt'
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.reflist.write_page(data, out, `*`, title, intro='', books=False, topics=None)

Write the index, or with `books` the ledger of books, from the records in `data`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
