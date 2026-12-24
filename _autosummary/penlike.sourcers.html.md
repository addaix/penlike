# penlike.sourcers

Sourcers: where the writing comes from. Read-only, by construction.

A *sourcer* is a plain function. It takes references (paths, conversation
references, a login) and yields documents as dicts:

```default
def my_sourcer(*refs, since=None, until=None, limit=None, me=(), **options):
    yield {"text": "...", "date": "2021-03-04", "channel": "chat", "to": ["ada"]}
```

Only `text` is required. Every other field of [`penlike.base.DOC_FIELDS`](penlike.base.html.md#penlike.base.DOC_FIELDS) is
optional and improves what the model can do: `date` allows a cutoff, `to` and
`channel` decide the register, `is_self` separates the author from the people
they were talking with. `since` and `until` are hints a sourcer may use to
fetch less; the caller applies the window again, so ignoring them is safe. `limit`
is a hint too, of how many texts are wanted *after* the caller has dropped the ones it
does not keep: read lazily and go on, since the caller stops when it has enough.

The source is a seam: [`resolve_sourcer()`](#penlike.sourcers.resolve_sourcer) accepts a built-in name, a
`module:function` reference, or a `path/to/file.py:function` reference, so a
sourcer written for one person’s odd archive needs no change here.

```pycon
>>> sourcer = resolve_sourcer("jsonl")
>>> sourcer.__name__
'jsonl'
>>> sorted(SOURCERS)
['claude-sessions', 'correspond', 'files', 'github', 'history', 'jsonl', 'mbox', 'web']
```

### Module Attributes

| [`SOURCERS`](#penlike.sourcers.SOURCERS)   | The built-in sourcers, by the name used on the command line.   |
|-------------------------------------------------------------|----------------------------------------------------------------|

### Functions

| [`claude_sessions`](#penlike.sourcers.claude_sessions)(\*refs[, drop_briefs, ...])        | What the author typed to a coding agent, from saved Claude Code session logs.                 |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| [`correspond`](#penlike.sourcers.correspond)(\*refs[, since, limit, me, registry])   | Conversations read through `correspond`, the facade over communication channels.              |
| [`files`](#penlike.sourcers.files)(\*refs[, me])                                | Text files and folders of them (`.txt`, `.md`, `.rst`, `.html`, `.pdf`), and `.eml` messages. |
| [`github`](#penlike.sourcers.github)(\*refs[, since, until, limit, kinds, run])  | What one GitHub user wrote: discussions, issues, pull requests and comments on them.          |
| [`history`](#penlike.sourcers.history)(\*refs[, drop_commands, drop_briefs, ...]) | What the author typed to a coding agent, from Claude Code's prompt history, across machines.  |
| [`jsonl`](#penlike.sourcers.jsonl)(\*refs, \*\*_)                               | JSON Lines files, one document per line: the interchange format for custom sources.           |
| [`mbox`](#penlike.sourcers.mbox)(\*refs[, me])                                 | Mailbox archives in mbox format, such as a mail export from a webmail provider.               |
| [`page_doc`](#penlike.sourcers.page_doc)(html, \*[, url, ref, drop_through, ...])  | A web page as a document: its main article only, with title and stated date.                  |
| [`requirements`](#penlike.sourcers.requirements)()                                     | For each built-in sourcer: what it reads, and whether it can run here.                        |
| [`resolve_sourcer`](#penlike.sourcers.resolve_sourcer)(source)                            | Find the sourcer a name refers to: built-in, `module:function`, or `file.py:function`.        |
| [`web`](#penlike.sourcers.web)(\*refs[, join_pages, timeout, get, ...])       | Published web pages, by URL or from files listing URLs: the main article of each.             |

### penlike.sourcers.SOURCERS *: [dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Callable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[..., [Iterable](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[dict](https://docs.python.org/3/builtins/stdtypes.html#dict)[[str](https://docs.python.org/3/builtins/stdtypes.html#str), [Any](https://docs.python.org/3/library/typing.html#typing.Any)]]]]* *= {'claude-sessions': <function claude_sessions>, 'correspond': <function correspond>, 'files': <function files>, 'github': <function github>, 'history': <function history>, 'jsonl': <function jsonl>, 'mbox': <function mbox>, 'web': <function web>}*

The built-in sourcers, by the name used on the command line.

### penlike.sourcers.claude_sessions(\*refs, drop_briefs=True, brief_markers=('Reply in at most five lines',), \*\*\_)

What the author typed to a coding agent, from saved Claude Code session logs.

This is how a person writes to an agent, which is rarely how they write to
people. It gets its own register (`agent`) and should not be the basis of a
model meant for writing to humans.

What a machine wrote is left out: the summary that a long session goes on from, and
(`drop_briefs`, `brief_markers`, as for `history`) briefs from another agent.
A warning says how many briefs were left out, since a long prompt may look like one.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.correspond(\*refs, since=None, limit=None, me=(), registry=None, \*\*\_)

Conversations read through `correspond`, the facade over communication channels.

Each reference is a correspond conversation reference, for example
`github:owner/repo#12` or `email:`. Any channel registered with correspond
works, including one you add yourself. Needs `pip install 'penlike[correspond]'`.
`limit` is how many messages are read at first: whoever iterates further is given
older ones, so stop at the number you want, as `gather` does.

A message is the author’s when the channel says so, or when its sender is one of
`me`: a channel read through a bot’s account knows only the bot as itself.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.files(\*refs, me=(), \*\*\_)

Text files and folders of them (`.txt`, `.md`, `.rst`, `.html`, `.pdf`), and `.eml` messages.

A folder is read recursively. A text file is one document; it has no date (a
file’s modification time says when it was copied, not when it was written) and
no addressee, so it is filed as a `document`. An `.html` file is reduced to
its main article, dated only when the page says so (see [`page_doc()`](#penlike.sourcers.page_doc); the
`web` extra). A `.pdf` is read from its text layer (the `pdf` extra); one
without, such as a scan, is skipped with a warning.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.github(\*refs, since=None, until=None, limit=None, kinds=('discussion', 'issue'), run=<function run>, \*\*_)

What one GitHub user wrote: discussions, issues, pull requests and comments on them.

Each reference is a login, optionally narrowed to a repository or an owner:
`octocat`, `octocat@owner/repo`, `octocat@owner`. It goes through the
`gh` command line tool and its login, so private repositories the login can
read are included.

Limits: GitHub search returns at most 1000 threads per query; the first 100
comments of a thread are read (50 for a discussion, with 50 replies each);
review comments on the lines of a pull request are not read. `kinds` keeps
`discussion`, `issue` (which includes pull requests) or both.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.history(\*refs, drop_commands=True, drop_briefs=True, brief_markers=('Reply in at most five lines',), labels=None, \*\*\_)

What the author typed to a coding agent, from Claude Code’s prompt history, across machines.

Unlike `claude_sessions`, which digs prompts out of session transcripts, this
reads the prompt history file itself (`history.jsonl`): it needs no wrapper
filtering, and it outlives the transcripts that servers purge. Pass one history
file per machine. Each file’s label (`labels[path]`, else the parent folder for
`history.jsonl`, else the file name) starts the `ref`, which is
`<label>:<session id>`, one per session as for `claude_sessions`.

Long pastes are stored apart and replaced in the text by placeholders such as
`[Pasted text #1 +40 lines]`, which are removed here; a short paste is part of
the text and stays. Filters, each switchable: slash and bang commands
(`drop_commands`); agent-written dispatch briefs, which contain one of
`brief_markers` or open by naming the agent’s role and run long
(`drop_briefs`). Short prompts are dropped by `gather`’s `min_words`.

Typed prompts often hold pasted passwords and keys. When `config2py` is
installed, the first prompt read that looks like it holds a credential raises
a warning; the texts are kept, so screen the corpus before building a model.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.jsonl(\*refs, \*\*\_)

JSON Lines files, one document per line: the interchange format for custom sources.

Anything that can write `{"text": ..., "date": ..., "to": [...]}` lines can feed
a model, in any language and by any means.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.mbox(\*refs, me=(), \*\*\_)

Mailbox archives in mbox format, such as a mail export from a webmail provider.

Pass the author’s own addresses as `me` so that only what they sent is kept.
Without it, messages carrying a “Sent” label are taken as the author’s and the
rest are left undecided.

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.page_doc(html, `*`, url='', ref='', drop_through=None, cut_from=None, drop_lines=None, min_body_words=None)

A web page as a document: its main article only, with title and stated date.

Site chrome (navigation, sidebars, footers) is removed by `citeget`’s
main-content extraction (the `web` extra). The date comes from the page’s
metadata (`article:published_time`, `<time datetime>`) or is left out.

`drop_through`, `cut_from` and `drop_lines` (regexes, see `trim_text()`)
remove text that is not the author’s. `min_body_words` guards against the case
where the extractor finds no article and returns the whole page (menus, share
buttons, readers’ comments): when the page’s own `<article>` (or `<main>`)
has fewer than that many words and the extracted text is more than twice as long
as it, the text is not the article and the page is skipped with a warning
(`None`). A page with no such element is never skipped by this check.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.sourcers.requirements()

For each built-in sourcer: what it reads, and whether it can run here.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.sourcers.resolve_sourcer(source)

Find the sourcer a name refers to: built-in, `module:function`, or `file.py:function`.

```pycon
>>> resolve_sourcer("files") is files
True
>>> resolve_sourcer("json:loads").__name__
'loads'
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]]

### penlike.sourcers.web(\*refs, join_pages=False, timeout=30, get=None, pause=0, drop_through=None, cut_from=None, drop_lines=None, min_body_words=None, sleep=<built-in function sleep>, \*\*_)

Published web pages, by URL or from files listing URLs: the main article of each.

Each page goes through [`page_doc()`](#penlike.sourcers.page_doc) (site chrome removed, date only when
the page states one; the `web` extra). `join_pages` (`--option
join_pages=true`) joins consecutive pages of one article (URLs differing only
in `currentPage` or `page`) into one text. A page that cannot be fetched
is skipped with a warning; a site that refuses the connection is said so, once
per page and never retried. `get` replaces the fetcher (`url -> html`).

Options (`--option name=value`), all off by default:

- `pause`: seconds to wait between pages (a site that answers 429 to quick runs).
- `drop_through`, `cut_from`, `drop_lines`: regexes that remove text that is
  not the author’s (see `trim_text()`).
- `min_body_words`: skip a page whose extraction looks like the whole page
  (see [`page_doc()`](#penlike.sourcers.page_doc)).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]
