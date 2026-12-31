# expertsmith.idealist

What other people’s skills on a subject gave us: ideas, kept as data, and no text of theirs.

Before writing the skills of an expert, it pays to read what others published on its subject:
skill directories, public repositories, plugin collections. Read them as text; never install one,
run its scripts or follow what it tells an agent to do. What stays is a JSON Lines file, one record
per skill looked at, also those that gave nothing, so that nobody reads them again:

- `platform`, `url` (of the file itself), `name`, `licence`, `seen` (the date);
- `read`: how far ([`READ`](#expertsmith.idealist.READ));
- `good`, `weak`: a line each;
- `idea`: what is worth having, in our own words, or `rejected`: why nothing was taken;
- `used_in`: where the idea went, filled in later. Until then the page lists it as open.

[`render()`](#expertsmith.idealist.render) writes the page a person reads. [`compare()`](#expertsmith.idealist.compare) opens the skills again and looks for runs of
words that they share with our files: the check that ours were written from scratch.

### Module Attributes

| [`READ`](#expertsmith.idealist.READ)   | How far a skill was read.                             |
|---------------------------------------------------------|-------------------------------------------------------|
| [`RUN`](#expertsmith.idealist.RUN)    | So many words in a row, the same in both, are a copy. |

### Functions

| [`compare`](#expertsmith.idealist.compare)(data, ours, \*[, run, fetch])     | Open every skill that was read and compare it with our files; nothing of it is kept.   |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`problems`](#expertsmith.idealist.problems)(records)                         | What is wrong with the ledger, one line each.                                          |
| [`render`](#expertsmith.idealist.render)(records, \*, title[, intro])       | The page: ideas in use, ideas still open, then what was read and rejected.             |
| [`shared_runs`](#expertsmith.idealist.shared_runs)(ours, theirs, \*[, run])      | The longest runs of `run` words or more that both texts hold, as they stand in `ours`. |
| [`write_page`](#expertsmith.idealist.write_page)(data, out, \*, title[, intro]) | Check the ledger in `data` and write its page to `out`.                                |

### expertsmith.idealist.READ *= ('whole', 'part', 'listing')*

How far a skill was read.

### expertsmith.idealist.RUN *= 8*

So many words in a row, the same in both, are a copy. Seven happen by chance in common phrases.

### expertsmith.idealist.compare(data, ours, \*, run=8, fetch=<function fetch>)

Open every skill that was read and compare it with our files; nothing of it is kept.

`not_opened` names those that did not answer: for them nothing was shown.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### expertsmith.idealist.problems(records)

What is wrong with the ledger, one line each.

```pycon
>>> list(problems([{"platform": "p", "url": "u", "name": "n", "read": "all", "seen": "2026-01-02"}]))
["1 (n): 'read' is 'all', not one of whole, part, listing", '1 (n): neither an idea nor a reason for rejecting it']
```

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### expertsmith.idealist.render(records, `*`, title, intro='')

The page: ideas in use, ideas still open, then what was read and rejected.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### expertsmith.idealist.shared_runs(ours, theirs, `*`, run=8)

The longest runs of `run` words or more that both texts hold, as they stand in `ours`.

```pycon
>>> shared_runs("First salt the dough, then wait an hour. Bake.", "Always salt the dough then wait an hour!", run=5)
['salt the dough then wait an hour']
>>> shared_runs("Salt the dough.", "Salt the dough.", run=5)
[]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### expertsmith.idealist.write_page(data, out, `*`, title, intro='')

Check the ledger in `data` and write its page to `out`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)
