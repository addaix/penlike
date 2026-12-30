> built 2026-12-30 11:41 UTC from 3d11857 (main) · penlike 0.0.19. Details: build_info.json

# index.html.md

# penlike

Model how an author writes, register by register, and give an agent what it needs to write in that style. The author can be one person (by default: you), a group, or any corpus.

```bash
pip install penlike
```

```bash
penlike new me --me you@example.org
penlike gather me mbox ~/mail/sent.mbox --until 2023-01-01
penlike build me
penlike brief --like me --channel email --to ada@example.org   # what to read before writing
penlike check draft.md --like me --style email.one             # what in the draft is not like you
```

penlike is made to be used by an agent. Its main surface is three skills:

```bash
gh skill install thorwhalen/penlike penlike --agent claude-code
gh skill install thorwhalen/penlike penlike-model --agent claude-code
gh skill install thorwhalen/penlike penlike-source --agent claude-code
```

or, from the installed package, with no network: `penlike install-skills --write`.

| Skill            | Use it to                                                                                  |
|------------------|--------------------------------------------------------------------------------------------|
| `penlike`        | write or rewrite a text in an author’s style (“write like me”, “in my technical register”) |
| `penlike-model`  | build a model, name its registers, add notes, keep it current                              |
| `penlike-source` | choose and read the texts, write a custom sourcer, screen for machine-written text         |

`gh skill` needs a recent GitHub CLI.

## What a model is

A person does not have one style. They write one way to a close colleague, another to a whole team, another in a technical discussion. penlike calls each of these a **register** and models each one separately.

A model holds:

- the author’s **texts**, each filed under a register;
- a **measured profile** of each register: sentence and word lengths, punctuation, contractions, function words, greetings and sign-offs, formatting habits, word sequences the author returns to;
- what sets each register apart from the author’s others;
- **notes** on what numbers miss, each with the texts it rests on;
- a way to pick **examples**.

When asked to write, `penlike brief` picks the register that fits the situation, and returns its profile, notes and examples. `penlike check` measures a draft against the same register and lists what differs, with figures.

`penlike brief --figures-only` gives the measured figures alone, for a reader who is not the author: no example, note, greeting, word sequence, or name of a model or register, since any of these can name somebody the author writes to.

## Your texts stay private

A model of how you write is private data, and so is everything in it. It is stored under `~/.local/share/penlike` (set `PENLIKE_DATA_DIR` to move it), never in a project folder. Do not commit a model, a profile, or texts it was built from to a repository.

## Use texts written before 2023

Since late 2022 a growing share of what people send has been drafted or polished by a language model. A model of you built from such text learns the machine’s habits as yours. The simplest protection is a date:

```bash
penlike gather me github your-login --until 2023-01-01
```

The trade-off is age: older text is cleaner and may be less like how you write now. Whatever you choose, `gather` tells you how many of the texts it kept are dated in the era of language models.

## Sources

```bash
penlike sources
```

| Sourcer           | Reads                                                                                                                                       |
|-------------------|---------------------------------------------------------------------------------------------------------------------------------------------|
| `mbox`            | a mailbox archive, such as a webmail export                                                                                                 |
| `github`          | what one login wrote: discussions, issues, pull requests and the comments on them, not line-by-line review comments (through the `gh` tool) |
| `correspond`      | any channel of the [correspond](https://github.com/thorwhalen/correspond) package (`pip install 'penlike[correspond]'`)                     |
| `files`           | text files, folders of them, `.html` pages (`penlike[web]`), `.pdf` text layers (`penlike[pdf]`), `.eml` messages                           |
| `web`             | published web pages by URL, or files listing URLs (`penlike[web]`)                                                                          |
| `jsonl`           | one JSON document per line                                                                                                                  |
| `claude-sessions` | what you typed to a coding agent, which is rarely how you write to people                                                                   |
| `history`         | your Claude Code prompt history, one file per machine: what you typed, short pastes included (screen it for pasted credentials)             |

When none fits, a sourcer is a plain function that yields dicts, referenced by where it lives:

```python
def read(*refs, since=None, until=None, limit=None, me=(), **options):
    for path in refs:
        ...
        yield {"text": body, "date": sent, "channel": "chat", "to": readers, "is_self": True}
```

```bash
penlike gather me ~/.config/penlike/sourcers/chat.py:read ~/exports/chat.json
```

Only `text` is required. `to` and `channel` decide the register, `date` allows a cutoff, `is_self` keeps other people’s writing out. Quoted replies and forwarded messages are removed from every text by rules over plain text, which can miss an unusual mail program: read a sample of what was gathered (`penlike docs me --full`). The `penlike-source` skill tells an agent how to write one for you.

## Registers

Texts are filed by **situation** first: email by number of readers (`email.one`, `email.few`, `email.many`), GitHub writing by opening or reply, and so on. Then penlike looks inside each for groups written differently, and proposes them:

```bash
penlike propose me
penlike register-add me close-colleagues --proposal email.one#2
```

A proposal is a question: you name the register, or decline. A named register keeps its identifier for good, and later texts join it when they are close enough. Routing, when you ask to write:

| You give                          | Register chosen                               |
|-----------------------------------|-----------------------------------------------|
| `--style close-colleagues`        | the one you named                             |
| `--to ada@example.org`            | the one you have used most with that reader   |
| `--channel email --audience many` | the one for that situation                    |
| nothing                           | the largest, and the brief says it is a guess |

## Blend styles

A blend is a mix of two or more models, by weight. Use it wherever one model goes:

```bash
penlike blend warm-docs me=2 house-style=1 --description "our docs, a little more like me"
penlike brief --like warm-docs --channel document
penlike check draft.md --like warm-docs
```

Weights count relative to each other: `me=2 house-style=1` is two thirds and one third. `me:email.one=2` keeps a source on one register, and one model can appear twice with two registers. The same command with other weights changes the blend; `penlike remove` deletes it and leaves its sources alone.

| Part of a model                             | In a blend                                                                                                                                                                   |
|---------------------------------------------|------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| figures (lengths, rates, habits)            | averaged by weight, with each source’s own figure next to the average                                                                                                        |
| figures too far apart                       | reported as a warning: the average is a style nobody has, so pick one source’s figure                                                                                        |
| notes                                       | not merged: shown whole under their source’s name, heaviest first; that order settles a contradiction between two sourced observations, and a hypothesis never wins over one |
| greetings, closing formulas, word sequences | kept, each with the name of its source; the names that sign them are left out                                                                                                |
| examples                                    | shared out by weight, each with the name of its author and without the signature at its end                                                                                  |
| a source with too few texts                 | left out of the averages and the check, and named; when that is every source, the check does not pass                                                                        |
| basis                                       | every source’s condition holds; none replaces another                                                                                                                        |

Only the recipe is saved. A blend is worked out from its sources at each use: rebuild a source and the blend follows; remove one and the blend stops with an error that names it, even if another model later takes its name.

## One person, a group, a corpus

```bash
penlike new me
penlike new house-style --kind group --basis consent
penlike new field-guide --kind corpus --basis public
```

| Kind     | Kept                        | Specific to it                                                              |
|----------|-----------------------------|-----------------------------------------------------------------------------|
| `person` | only the author’s own texts | registers by reader, greetings and sign-offs, how they write to each person |
| `group`  | everyone’s texts            | shared conventions; individual habits average out                           |
| `corpus` | everything                  | text types; readers and dates are often unknown                             |

Measuring and checking are the same in all three. What differs is what is kept, how texts are filed, and what may be claimed.

## Screening for machine-written text (optional)

```bash
penlike screen me --tier cheap          # says what it would cost; changes nothing
penlike screen me --tier cheap --run
```

| Tier    | What it does                                                                                  | Cost                                                                   |
|---------|-----------------------------------------------------------------------------------------------|------------------------------------------------------------------------|
| `date`  | excludes texts dated on or after a cutoff                                                     | none                                                                   |
| `cheap` | wording, mechanics, sentence shapes, rhythm (`pip install 'penlike[screen]'`)                 | no model, no network; milliseconds a text                              |
| `heavy` | adds detectors that run small language models on your machine (`pip install 'ductus[local]'`) | processor time, timed on a sample first; a model download on first use |
| `agent` | an agent reads each text                                                                      | model tokens, in proportion to the corpus                              |

Without `--run`, nothing is changed and the cost is stated. Flagged texts are excluded, never deleted: `penlike exclude me <id> --undo` puts one back. No detector is reliable on one short text, and each accuses some human writing. The date is the tier to trust. Screening uses [ductus](https://github.com/thorwhalen/ductus).

## Which author, when: the guide

A model says how one author writes. When you hold several (yourself, a few published styles) the open question is which one fits a given subject, audience or part of a text, and what not to overdo. That is the **author-choice guide**: one private prose file, `config/guide.md` under the data folder, that you or an agent on your behalf keeps.

```bash
penlike guide                                              # read it before choosing a model
penlike guide-add "The deadpan one for anything about measurement." --source "essay 12 review"
```

`guide-add` appends a dated line to the guide’s log (a line without `--source` is marked as the agent’s inference); larger edits go in the file itself. The `penlike` skill reads the guide whenever a request leaves the choice of author open.

## Writing to someone, in your voice

penlike answers “how does the author write?”. [acquaint](https://github.com/thorwhalen/acquaint) answers a different question: “what does this reader need?”. To write to a known person in your own voice, use both: penlike for the voice, acquaint for the reader. The `penlike` skill does this when acquaint is installed.

## From Python

```python
import penlike

penlike.new("me", me=["you@example.org"])
penlike.gather("me", "mbox", ["sent.mbox"], until="2023-01-01")
penlike.build("me")
brief = penlike.brief(like="me", channel="email", to=["ada@example.org"])
print(brief["text"])
report = penlike.check(draft, like="me", style=brief["register"])
for item in report["discrepancies"]:
    print(item["message"])
```

Every verb returns a JSON-ready dict with `ok`, a `summary` and usually a `text`. The same verbs are served over MCP by `penlike-mcp` (`pip install 'penlike[mcp]'`), except those that reach into the machine: gathering, deleting a model, writing batch files and linking skills stay at the terminal.

## Limits

- Passing `check` means the measurable surface of a draft matches the author. It does not mean a reader who knows them would take the text for theirs.
- Imitation by a language model works best on structured writing and worst on informal, personal writing.
- A register with under about 2000 words is marked provisional; its figures are rough.
- The word lists (function words, hedges, greetings) are English. On other languages the lengths, punctuation and formatting features still hold.
- The thresholds used to propose registers were set on synthetic text. Treat proposals as questions.

## Responsible use

Build a model of your own writing, or of an author who agreed to it. Do not present a text as written by someone who neither wrote nor approved it. Follow the usage policy of the language model you use. Every model records the basis on which it was made.

## Research

The design follows a review of the literature on stylometry, style imitation with language models, and register: [misc/docs/research_report.md](misc/docs/research_report.md). The design record is [misc/docs/design.md](misc/docs/design.md).


# api.html.md

# API reference

| [`penlike`](_autosummary/penlike.html.md#module-penlike)   | Model how an author, a group or a corpus writes, and write in that style.   |
|---------------------------------------------------------------------------|-----------------------------------------------------------------------------|


# _autosummary/penlike.html.md

# penlike

Model how an author, a group or a corpus writes, and write in that style.

penlike keeps a *model* of a writer: their texts, filed by register (the situation
a text was written in), a measured profile of each register, notes on what numbers
miss, and examples. An agent asks for a brief before writing and checks its draft
afterwards.

```pycon
>>> import penlike
>>> files = {}
>>> _ = penlike.new("ada", files=files)
>>> penlike.models(files=files)["summary"]
'1 model(s)'
```

Everything a model holds is private and lives under the user’s data folder
(`~/.local/share/penlike` by default), never in a project.

### Functions

| [`assign`](_autosummary/penlike.html.md#penlike.assign)(model, register, ids, \*[, data_dir, ...])   | File texts under a register by hand.                                                      |
|------------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`batches`](_autosummary/penlike.html.md#penlike.batches)(model, \*[, register, size, ...])           | Write a register's texts into batch files for reader agents, and return their paths.      |
| [`blend`](_autosummary/penlike.html.md#penlike.blend)(model, sources, \*[, description, ...])       | Make a blend of two or more models, or change the weights of one.                         |
| [`brief`](_autosummary/penlike.html.md#penlike.brief)(\*[, like, style, channel, to, ...])          | Everything needed to write in an author's style, for one piece of writing.                |
| [`build`](_autosummary/penlike.html.md#penlike.build)([model, reference, situate, lam, ...])        | File every text under a register and measure each register's profile.                     |
| [`check`](_autosummary/penlike.html.md#penlike.check)(text, \*[, like, style, channel, to, ...])    | Measure a draft against the author's register and list what differs.                      |
| [`data_dir`](_autosummary/penlike.html.md#penlike.data_dir)([data_dir])                                | The data root: the argument, else `$PENLIKE_DATA_DIR`, else the user data folder.         |
| [`docs`](_autosummary/penlike.html.md#penlike.docs)([model, register, excluded, limit, ...])       | List a model's texts: id, date, register and the first words.                             |
| [`exclude`](_autosummary/penlike.html.md#penlike.exclude)(model, ids, \*[, reason, undo, ...])        | Keep texts out of the model without deleting them, or put them back with `undo`.          |
| [`exemplars`](_autosummary/penlike.html.md#penlike.exemplars)(\*[, like, style, channel, to, ...])      | Pick texts by the author to show as examples, for the register the request routes to.     |
| [`gather`](_autosummary/penlike.html.md#penlike.gather)(model, source[, refs, since, until, ...])    | Read texts from a source into a model.                                                    |
| [`install_skills`](_autosummary/penlike.html.md#penlike.install_skills)(\*[, target, write])                 | Link the skills and agents shipped with penlike into an agent host's folders.             |
| [`measure`](_autosummary/penlike.html.md#penlike.measure)(text)                                       | Measure one text's style, on its own: lengths, punctuation, habits, greeting and closing. |
| [`models`](_autosummary/penlike.html.md#penlike.models)(\*[, data_dir, files])                       | List the models in the store, with what each is a model of.                               |
| [`new`](_autosummary/penlike.html.md#penlike.new)(model, \*[, kind, description, basis, ...])     | Make an empty model.                                                                      |
| [`normalize_doc`](_autosummary/penlike.html.md#penlike.normalize_doc)(raw, \*[, source])                    | Make a well-formed document from whatever a sourcer yielded.                              |
| [`note`](_autosummary/penlike.html.md#penlike.note)(model, text, \*[, register, source, ...])      | Record something about how the author writes that numbers do not capture.                 |
| [`notes`](_autosummary/penlike.html.md#penlike.notes)([model, register, data_dir, files])           | Read the notes on a model: one register's, or all of them.                                |
| [`guide`](_autosummary/penlike.html.md#penlike.guide)(\*[, data_dir, files])                        | The author-choice guide: which model to write with, in which situation.                   |
| [`guide_add`](_autosummary/penlike.html.md#penlike.guide_add)(text, \*[, source, data_dir, files])      | Append one dated line to the author-choice guide's log.                                   |
| [`propose`](_autosummary/penlike.html.md#penlike.propose)([model, lam, min_size, ...])                | Look for registers nobody named yet: groups of texts that are written differently.        |
| [`register_add`](_autosummary/penlike.html.md#penlike.register_add)(model, name, \*[, parent, ...])        | Name a register and put texts in it, from a proposal or from a list of text ids.          |
| [`register_edit`](_autosummary/penlike.html.md#penlike.register_edit)(model, register, \*[, name, ...])     | Give a register a display name or a description.                                          |
| [`register_merge`](_autosummary/penlike.html.md#penlike.register_merge)(model, register, into, \*[, ...])    | Merge one register into another, when the two turn out to be written the same way.        |
| [`registers`](_autosummary/penlike.html.md#penlike.registers)([model, data_dir, files])                 | List a model's registers: how much text each rests on, and what it was named.             |
| [`remove`](_autosummary/penlike.html.md#penlike.remove)(model, \*[, yes, data_dir, files])           | Delete a model and everything in it.                                                      |
| [`resolve_sourcer`](_autosummary/penlike.html.md#penlike.resolve_sourcer)(source)                             | Find the sourcer a name refers to: built-in, `module:function`, or `file.py:function`.    |
| [`route`](_autosummary/penlike.html.md#penlike.route)(\*[, like, style, channel, to, ...])          | Choose the register for a piece of writing, and say why it was chosen.                    |
| [`screen`](_autosummary/penlike.html.md#penlike.screen)(model, \*[, tier, cutoff, run, ...])         | Screen a model's texts for machine-written content.                                       |
| [`show`](_autosummary/penlike.html.md#penlike.show)([model, data_dir, files])                      | Show one model: what it is of, where its texts came from, and its registers.              |
| [`situate`](_autosummary/penlike.html.md#penlike.situate)(doc)                                        | The situational register of a document, from its metadata alone.                          |
| [`sources`](_autosummary/penlike.html.md#penlike.sources)()                                           | List the built-in sourcers, what each reads, and whether it can run on this machine.      |
| [`use`](_autosummary/penlike.html.md#penlike.use)(model, \*[, data_dir, files])                   | Make a model the default, the one meant by "write like me".                               |

### Classes

| [`ModelStore`](_autosummary/penlike.html.md#penlike.ModelStore)(name, \*[, data_dir, files])   | One model's files: documents, registers, profiles and notes.   |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------------|

### Exceptions

| [`PenlikeError`](_autosummary/penlike.html.md#penlike.PenlikeError)   | An error whose message tells the caller what to do next.   |
|-----------------------------------------------------------------|------------------------------------------------------------|

### *class* penlike.ModelStore(name, `*`, data_dir=None, files=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One model’s files: documents, registers, profiles and notes.

`files` is the seam. The default is a local folder; any `MutableMapping` of
relative path to text works, which is how tests run without touching a disk.

#### batch_title(number='')

The first line of the model’s batch file `number` (how it starts, without one).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### delete()

Delete every file of the model, its batch files included, and return how many.

Other files in its work folder stay: see [`work_keys()`](_autosummary/penlike.html.md#penlike.ModelStore.work_keys). When a deletion is
refused the others are still made, and `RemovalStopped` says what is left;
`model.json` goes last and then stays, so that the model is still listed.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### require()

Return self, or explain how to make the model when it does not exist.

* **Return type:**
  [`ModelStore`](_autosummary/penlike.store.html.md#penlike.store.ModelStore)

#### work_keys()

The files of the model’s work folder: its batch files, and any other file.

A batch file is told by its name and its first line; a file someone else put
there, even one named like a batch, is among the others, and so is one that
cannot be read. Hidden files, which the store does not list, are in neither.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### *exception* penlike.PenlikeError

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

An error whose message tells the caller what to do next.

### penlike.assign(model, register, ids, `*`, data_dir=None, files=None)

File texts under a register by hand. The choice is kept through every later build.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.batches(model, `*`, register=None, size=30, data_dir=None, files=None)

Write a register’s texts into batch files for reader agents, and return their paths.

The files go under the data root (`work/<model>/`), never into a project
folder. Each holds `size` texts with their ids, so that a note can cite them.
This run’s old batch files (`<register>-batch-NNN.md`; every register’s when no
`register` is given) are replaced; any other file in that folder (a URL list, a
note, another register’s batches) is left alone.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.blend(model, sources, `*`, description=None, data_dir=None, files=None)

Make a blend of two or more models, or change the weights of one.

Each of `sources` is `model`, `model=weight` or `model:register=weight`.
Weights count relative to each other (`me=2 house=1` is two thirds and one third).
Naming a register keeps that source on it; otherwise each source is routed by the
situation, like a model on its own. One model may appear twice, with two registers.

Only the recipe is saved. The blend is worked out from its sources at each use, so it
follows them when they are rebuilt. Write with it as with any model:
`brief --like <blend>`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.brief(`*`, like=None, style=None, channel=None, to=None, audience=None, reply=False, n=5, words=None, figures_only=False, data_dir=None, files=None)

Everything needed to write in an author’s style, for one piece of writing.

Routes the request to a register, then returns that register’s measured
profile, the notes on it, and examples by the author. Read it before
drafting; check the draft against the same register afterwards.

For a blend the figures are averaged by weight, and the notes and examples are
given source by source, each under its name. `warnings` lists where the sources
are too far apart for the average to describe anybody.

`figures_only` leaves out every word that comes from the texts or from the people
who keep the model: examples, notes, descriptions, greetings, signatures, word
sequences, and the names of models and registers. Any of them can name somebody the
author writes to. Use it when the reader of the brief is not the author.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.build(model=None, `*`, reference=None, situate=None, lam=None, data_dir=None, files=None)

File every text under a register and measure each register’s profile.

Texts are filed by situation (`situate`, a `module:function` reference,
replaces the rule). Texts that a person assigned by hand stay where they were
put. Where a register has named finer registers, each new text joins the
nearest one if it is within `lam` of it, and otherwise waits in the parent.

`reference` names another model to contrast with (a population, a sector).
Without it each register is contrasted with the author’s other registers.

The model remembers `situate`, `reference` and `lam`: a later build, and the
build that naming or merging a register sets off, uses them again. An empty
`situate` or `reference` goes back to the default.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.check(text, `*`, like=None, style=None, channel=None, to=None, audience=None, reply=False, threshold=2.0, data_dir=None, files=None)

Measure a draft against the author’s register and list what differs.

Each discrepancy gives the draft’s figure and the author’s usual one, so it can
be acted on. `ok` is true when nothing differs by more than `threshold` of
the author’s own spread. Passing the check means the measurable surface
matches; it does not mean the draft would pass for the author’s.

Against a blend, the discrepancies are from the weighted averages, and the
function-word distance is given to each source on its own. A source with too few
texts is not checked against and is named; when that is all of them, `ok` is false.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.data_dir(data_dir=None)

The data root: the argument, else `$PENLIKE_DATA_DIR`, else the user data folder.

```pycon
>>> data_dir("somewhere").is_absolute()
True
```

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### penlike.docs(model=None, `*`, register=None, excluded=False, limit=20, full=False, data_dir=None, files=None)

List a model’s texts: id, date, register and the first words. `full` prints whole texts.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.exclude(model, ids, `*`, reason='by hand', undo=False, data_dir=None, files=None)

Keep texts out of the model without deleting them, or put them back with `undo`.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.exemplars(`*`, like=None, style=None, channel=None, to=None, audience=None, reply=False, n=5, words=None, data_dir=None, files=None)

Pick texts by the author to show as examples, for the register the request routes to.

Texts to the same readers come first, then a spread over readers and dates.
`words` prefers examples near the length of what is to be written. A register
of long texts gives up to three excerpts of about `words` words instead:
whole paragraphs from the middle of a text, labelled with the text’s id. A blend
shares `n` out by weight, and every example names the source it is by and has the
signature at its end removed.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.gather(model, source, refs=None, `*`, since=None, until=None, limit=None, include_others=False, min_words=5, dry_run=False, option=None, data_dir=None, files=None)

Read texts from a source into a model.

`source` is a built-in sourcer (see `sources`) or a reference to your own.
`since` and `until` bound the dates kept (`until` is exclusive). For a
person model only the author’s own texts are kept unless `include_others`.
Texts already in the model are skipped. `option` passes `key=value`
settings to the sourcer. `dry_run` counts without storing.

The result says how many kept texts are dated in the era of language models,
because those may not be the author’s own words.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.guide(`*`, data_dir=None, files=None)

The author-choice guide: which model to write with, in which situation.

Models say how an author writes; the guide says when to write like whom (the
subject, the audience, the part of the text) and what not to overdo. It is kept
by the person or by an agent on their behalf, with `guide-add` for a dated line
or by editing the file. Read it whenever a request leaves the choice of author
open.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.guide_add(text, `*`, source=None, data_dir=None, files=None)

Append one dated line to the author-choice guide’s log.

The line records a preference or a lesson about which model to use when, for
example “DFW only for a few sarcastic passages, never a whole section”.
`source` says where it came from (a request, an essay, a review); a line with
none is the agent’s own inference and is marked so. Larger edits go in the file
itself (`penlike guide` prints its path).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.install_skills(`*`, target=None, write=False)

Link the skills and agents shipped with penlike into an agent host’s folders.

The target defaults to `~/.claude`. Without `write` it only says what it would do.

```pycon
>>> result = install_skills()
>>> result["dry_run"], len(result["skills"]) > 0
(True, True)
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.measure(text)

Measure one text’s style, on its own: lengths, punctuation, habits, greeting and closing.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.models(`*`, data_dir=None, files=None)

List the models in the store, with what each is a model of.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.new(model, `*`, kind='person', description='', basis='self', me=None, default=False, data_dir=None, files=None)

Make an empty model.

`kind` is person, group or corpus. `basis` records why the texts may be
imitated: self, consent or public. `me` lists the author’s own addresses and
handles, used to tell their texts from their correspondents’. The first model
made becomes the default.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.normalize_doc(raw, `*`, source='')

Make a well-formed document from whatever a sourcer yielded.

Quoted material is removed, the date is put in ISO form, the audience is derived
when it was not given, and the id is computed from the cleaned text. Unknown keys
are kept under `flags` so that a custom sourcer can carry extra metadata.

```pycon
>>> doc = normalize_doc({"text": "> quoted\nFine by me.", "date": "2020", "mood": "calm"})
>>> doc["text"], doc["date"][:4], doc["flags"]
('Fine by me.', '2020', {'mood': 'calm'})
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.note(model, text, `*`, register='general', source=None, data_dir=None, files=None)

Record something about how the author writes that numbers do not capture.

For example how they open a request, what they explain and what they assume,
how they disagree. `source` says what the note rests on (text ids, such as
`doc:3f2a...`); a note without one is filed as a hypothesis. `register` is
`general` for what holds everywhere, and the only one on a blend, where a note
says how a conflict between the sources was settled.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.notes(model=None, `*`, register=None, data_dir=None, files=None)

Read the notes on a model: one register’s, or all of them.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.propose(model=None, `*`, lam=1.25, min_size=5, min_separation=1.6, data_dir=None, files=None)

Look for registers nobody named yet: groups of texts that are written differently.

Returns proposals, each with the texts in it, what sets it apart and whom the
texts were for. Read a few of its `typical_docs`, then name it with
`register-add --proposal`. Lower `lam` to find finer groups, and
`min_separation` to see groups that stand less clearly apart.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.register_add(model, name, `*`, parent=None, description='', proposal=None, ids=None, lam=1.25, min_size=5, min_separation=1.6, data_dir=None, files=None)

Name a register and put texts in it, from a proposal or from a list of text ids.

The texts are pinned there, and they are what later texts are compared with.
Use the same `lam`, `min_size` and `min_separation` as the `propose` call
the proposal came from.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.register_edit(model, register, `*`, name=None, description=None, data_dir=None, files=None)

Give a register a display name or a description. Its identifier never changes.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.register_merge(model, register, into, `*`, data_dir=None, files=None)

Merge one register into another, when the two turn out to be written the same way.

Later builds file the texts of the merged register under the other one too, until
`register-add` makes a register of that name again.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.registers(model=None, `*`, data_dir=None, files=None)

List a model’s registers: how much text each rests on, and what it was named.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.remove(model, `*`, yes=False, data_dir=None, files=None)

Delete a model and everything in it. Without `yes` it only says what would go.

The batch files made from its texts (see `batches`) go too. A removal that was
stopped halfway can be repeated. Any other file in its work folder is listed under
`left` and never deleted, and so is a folder that cannot be read; when that folder is
one of the model’s own, nothing is deleted and an error says so. Hidden files, such as
an editor’s backups, are neither deleted nor listed. The blends made from the model are listed under `used_by`: they
stay, and cannot be used without it. The models built with it as their reference are
listed under `reference_of`: they can be used, and not built again without another
reference. A model that cannot be read is listed under `unread`, since it may be one
of them. The default model stays the default while its removal is refused.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.resolve_sourcer(source)

Find the sourcer a name refers to: built-in, `module:function`, or `file.py:function`.

```pycon
>>> resolve_sourcer("files") is files
True
>>> resolve_sourcer("json:loads").__name__
'loads'
```

* **Return type:**
  [`Callable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Callable)[[`...`](https://docs.python.org/3/builtins/constants.html#Ellipsis), [`Iterable`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterable)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]]

### penlike.route(`*`, like=None, style=None, channel=None, to=None, audience=None, reply=False, data_dir=None, files=None)

Choose the register for a piece of writing, and say why it was chosen.

Name a `style`, or describe the situation: the `channel` (email, github,
…), whom it is `to`, the `audience` size (one, few, many, public), and
whether it is a `reply`. With nothing given, the register with the most text
is returned and marked as a fallback.

In a blend every source is routed on its own. A `style` applies to the sources
that have it, and `model:register+model:register` names one for each.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.screen(model, `*`, tier='date', cutoff='2022-11-30', run=False, sample=5, data_dir=None, files=None)

Screen a model’s texts for machine-written content. States the cost first.

Tiers: date (free), cheap (no model), heavy (local models), agent (tokens).
Without `run` nothing is changed: the call reports what the tier does, what it
costs on this corpus, and for the date tier how many texts it would exclude.
With `run` the flagged texts are excluded (never deleted; `exclude --undo`
puts them back).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.show(model=None, `*`, data_dir=None, files=None)

Show one model: what it is of, where its texts came from, and its registers.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.situate(doc)

The situational register of a document, from its metadata alone.

Email is filed by how many people it was for, GitHub writing by whether it
opens a thread or answers in one, agent prompts and plain documents each under
one key. Any other channel is filed as `<channel>.<audience>`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.sources()

List the built-in sourcers, what each reads, and whether it can run on this machine.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### penlike.use(model, `*`, data_dir=None, files=None)

Make a model the default, the one meant by “write like me”.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)

### Modules

| [`base`](_autosummary/penlike.base.html.md#module-penlike.base)           | The shared vocabulary: the document record, text cleaning, dates and the error type.      |
|-------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------------|
| [`blending`](_autosummary/penlike.blending.html.md#module-penlike.blending)   | Blends: a recipe that names several models and how much of each to use.                   |
| [`data`](_autosummary/penlike.data.html.md#module-penlike.data)           | The skills and agents shipped with penlike, as package data.                              |
| [`features`](_autosummary/penlike.features.html.md#module-penlike.features)   | Measure how a text is written: the cheap tier, standard library only.                     |
| [`mcp`](_autosummary/penlike.mcp.html.md#module-penlike.mcp)             | MCP over stdio: the same verbs, for local MCP clients.                                    |
| [`profile`](_autosummary/penlike.profile.html.md#module-penlike.profile)     | Profiles: what a set of texts has in common, and how far a draft is from it.              |
| [`routing`](_autosummary/penlike.routing.html.md#module-penlike.routing)     | Registers: filing texts by situation, finding new ones, and routing a request to one.     |
| [`screening`](_autosummary/penlike.screening.html.md#module-penlike.screening) | Screening: keeping machine-written text out of a model of a person.                       |
| [`sourcers`](_autosummary/penlike.sourcers.html.md#module-penlike.sourcers)   | Sourcers: where the writing comes from.                                                   |
| [`store`](_autosummary/penlike.store.html.md#module-penlike.store)         | Where models live, and the one object that reads and writes them.                         |
| [`tools`](_autosummary/penlike.tools.html.md#module-penlike.tools)         | The verbs: every operation penlike offers, as plain functions returning JSON-ready dicts. |


# _autosummary/penlike.base.html.md

# penlike.base

The shared vocabulary: the document record, text cleaning, dates and the error type.

A *document* is one piece of writing plus the situation it was written in. It is a plain
`dict` so that it round-trips through JSON and so that a custom sourcer can be written
by anyone (or any agent) without importing a class. [`normalize_doc()`](_autosummary/penlike.base.html.md#penlike.base.normalize_doc) is the one
place that decides what a well-formed document looks like.

```pycon
>>> doc = normalize_doc({"text": "Hello there.", "channel": "email", "to": ["ada@example.org"]})
>>> doc["audience"], doc["words"], len(doc["id"])
('one', 2, 16)
```

### Module Attributes

| [`AI_ERA_START`](_autosummary/penlike.base.html.md#penlike.base.AI_ERA_START)   | The public release of ChatGPT.                 |
|-----------------------------------------------------------------|------------------------------------------------|
| [`DOC_FIELDS`](_autosummary/penlike.base.html.md#penlike.base.DOC_FIELDS)     | Every field a document may carry.              |
| [`RESERVED_NAMES`](_autosummary/penlike.base.html.md#penlike.base.RESERVED_NAMES) | Names that a model or a register may not take. |

### Functions

| [`audience_of`](_autosummary/penlike.base.html.md#penlike.base.audience_of)(to[, cc, public])    | The size of the readership: `one`, `few` (2 to 5), `many`, `public` or `unknown`.      |
|-----------------------------------------------------------------------------------|----------------------------------------------------------------------------------------|
| [`check_name`](_autosummary/penlike.base.html.md#penlike.base.check_name)(name)                 | Validate the name of a model or a register, which is also the name of its files.       |
| [`doc_id`](_autosummary/penlike.base.html.md#penlike.base.doc_id)(text)                     | A stable id for a text: the first 16 hex digits of its SHA-256, whitespace-blind.      |
| [`normalize_doc`](_autosummary/penlike.base.html.md#penlike.base.normalize_doc)(raw, \*[, source]) | Make a well-formed document from whatever a sourcer yielded.                           |
| [`parse_date`](_autosummary/penlike.base.html.md#penlike.base.parse_date)(value)                | Turn a date in any common form into ISO 8601 UTC, or `None`.                           |
| [`prose_of`](_autosummary/penlike.base.html.md#penlike.base.prose_of)(text)                   | The prose of a text: code blocks, inline code and bare links replaced by placeholders. |
| [`strip_quoted`](_autosummary/penlike.base.html.md#penlike.base.strip_quoted)(text)               | Remove what the author did not write: quoted replies and forwarded mail.               |
| [`word_count`](_autosummary/penlike.base.html.md#penlike.base.word_count)(text)                 | Count words (letters, with inner apostrophes).                                         |

### Exceptions

| [`PenlikeError`](_autosummary/penlike.base.html.md#penlike.base.PenlikeError)   | An error whose message tells the caller what to do next.   |
|-----------------------------------------------------------------|------------------------------------------------------------|

### penlike.base.AI_ERA_START *= '2022-11-30'*

The public release of ChatGPT. Text dated on or after this day may have been written
or edited by a language model, so a corpus meant to capture a person is safest when
it stops before it. It is a default for warnings, never a silent filter.

### penlike.base.DOC_FIELDS *= ('id', 'text', 'date', 'source', 'ref', 'channel', 'kind', 'title', 'author', 'is_self', 'to', 'cc', 'audience', 'reply', 'url', 'register', 'pinned', 'excluded', 'flags', 'words')*

Every field a document may carry. Only `text` is required from a sourcer.

### *exception* penlike.base.PenlikeError

Bases: [`Exception`](https://docs.python.org/3/builtins/exceptions.html#Exception)

An error whose message tells the caller what to do next.

### penlike.base.RESERVED_NAMES *= ('general',)*

Names that a model or a register may not take.

### penlike.base.audience_of(to, cc=(), `*`, public=False)

The size of the readership: `one`, `few` (2 to 5), `many`, `public` or `unknown`.

Recipient count has a measured effect on how formally people write email, so it
is part of the situation a text is filed under.

```pycon
>>> audience_of(["a@example.org"]), audience_of(["a", "b"], ["c"]), audience_of([])
('one', 'few', 'unknown')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.base.check_name(name)

Validate the name of a model or a register, which is also the name of its files.

Lowercase letters, digits, `.`, `_` and `-`, starting with a letter or a
digit, with no `..`. Anything else could name a file outside the data folder.

```pycon
>>> check_name("me"), check_name("email.one")
('me', 'email.one')
>>> check_name("../outside")
Traceback (most recent call last):
    ...
penlike.base.PenlikeError: '../outside' is not a usable name: use lowercase ...
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.base.doc_id(text)

A stable id for a text: the first 16 hex digits of its SHA-256, whitespace-blind.

```pycon
>>> doc_id("Hello  there.") == doc_id("Hello there. ")
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.base.normalize_doc(raw, `*`, source='')

Make a well-formed document from whatever a sourcer yielded.

Quoted material is removed, the date is put in ISO form, the audience is derived
when it was not given, and the id is computed from the cleaned text. Unknown keys
are kept under `flags` so that a custom sourcer can carry extra metadata.

```pycon
>>> doc = normalize_doc({"text": "> quoted\nFine by me.", "date": "2020", "mood": "calm"})
>>> doc["text"], doc["date"][:4], doc["flags"]
('Fine by me.', '2020', {'mood': 'calm'})
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.base.parse_date(value)

Turn a date in any common form into ISO 8601 UTC, or `None`.

A naive value is read as UTC. A bare year or day is accepted.

```pycon
>>> parse_date("2021-03-04")
'2021-03-04T00:00:00+00:00'
>>> parse_date("Thu, 4 Mar 2021 10:00:00 +0100")
'2021-03-04T09:00:00+00:00'
>>> parse_date("2023")
'2023-01-01T00:00:00+00:00'
>>> parse_date("") is None
True
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.base.prose_of(text)

The prose of a text: code blocks, inline code and bare links replaced by placeholders.

Style is measured on prose. Code and links are somebody else’s tokens, and they
would swamp punctuation and word-length figures in technical writing.

```pycon
>>> prose_of("Call `f(x)` then see https://example.org/a for more.")
'Call CODE then see LINK for more.'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.base.strip_quoted(text)

Remove what the author did not write: quoted replies and forwarded mail.

A model of an author built from text that includes the messages they were
answering is a model of their correspondents. Lines starting with `>` go, and
everything from a reply header (“On <date>, <someone> wrote:”, “Original
Message”, a block of mail headers) onward goes. This is a heuristic over
plain text: check a sample of what was gathered.

```pycon
>>> strip_quoted("Sounds good.\n\nOn Mon, 1 Feb 2021, Ada wrote:\n> Shall we?")
'Sounds good.'
>>> strip_quoted("> earlier point\nI agree with this.")
'I agree with this.'
>>> strip_quoted("Here is the plan.\n\nOn Monday I wrote:\nship it")
'Here is the plan.\n\nOn Monday I wrote:\nship it'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.base.word_count(text)

Count words (letters, with inner apostrophes).

```pycon
>>> word_count("Don't stop, it's 3pm.")
4
```

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)


# _autosummary/penlike.blending.html.md

# penlike.blending

Blends: a recipe that names several models and how much of each to use.

A blend is a model of kind `blend`. It is saved as its recipe only: the names of its
sources, a weight for each, and optionally the register to take from a source. It holds
no text, no figure and no copy of a source’s notes. Everything else is worked out from
the sources each time the blend is used, so a source that is rebuilt changes the blend,
and one that is removed stops it with an error.

What code does and what is left to the reader of the brief:

- figures (lengths, rates, shares of texts) are averaged by weight, in
  [`penlike.profile.blend_profiles()`](_autosummary/penlike.profile.html.md#penlike.profile.blend_profiles);
- where the average describes no source, code finds it and says so
  ([`conflict_lines()`](_autosummary/penlike.blending.html.md#penlike.blending.conflict_lines));
- notes are prose and are never merged. They are shown whole under their source’s name,
  heaviest source first, and whoever writes settles a contradiction by that order.

```pycon
>>> recipe = [parse_source("ada=3"), parse_source("grace:document")]
>>> [(source_name(s), share) for s, share in zip(recipe, shares(recipe))]
[('ada', 0.75), ('grace:document', 0.25)]
```

### Module Attributes

| [`BLEND`](_autosummary/penlike.blending.html.md#penlike.blending.BLEND)   | The kind of a model that is a recipe over other models.   |
|----------------------------------------------------------|-----------------------------------------------------------|

### Functions

| [`conflict_lines`](_autosummary/penlike.blending.html.md#penlike.blending.conflict_lines)(profile)   | Where the sources of a blended profile are too far apart for their average to mean anything.                            |
|----------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| [`describe_recipe`](_autosummary/penlike.blending.html.md#penlike.blending.describe_recipe)(sources)  | A recipe in one line.                                                                                                   |
| [`parse_source`](_autosummary/penlike.blending.html.md#penlike.blending.parse_source)(spec)        | Read one source of a blend, written `model`, `model=2` or `model:register=2`.                                           |
| [`read_style`](_autosummary/penlike.blending.html.md#penlike.blending.read_style)(style, models) | Read what [`write_style()`](_autosummary/penlike.blending.html.md#penlike.blending.write_style) wrote, or `None` when `style` is a plain name. |
| [`shares`](_autosummary/penlike.blending.html.md#penlike.blending.shares)(sources)           | The weights as parts of one, whatever they sum to.                                                                      |
| [`source_name`](_autosummary/penlike.blending.html.md#penlike.blending.source_name)(source)       | A source as it is written in a recipe, without its weight.                                                              |
| [`split_count`](_autosummary/penlike.blending.html.md#penlike.blending.split_count)(n, parts)     | Divide `n` examples by weight, with one for every source when there are enough.                                         |
| [`uncounted_lines`](_autosummary/penlike.blending.html.md#penlike.blending.uncounted_lines)(profile)  | Which sources of a blended profile have too few texts to be averaged or checked against.                                |
| [`write_style`](_autosummary/penlike.blending.html.md#penlike.blending.write_style)(chosen)       | The `style` that names one register for each source of a blend.                                                         |

### penlike.blending.BLEND *= 'blend'*

The kind of a model that is a recipe over other models.

### penlike.blending.conflict_lines(profile)

Where the sources of a blended profile are too far apart for their average to mean anything.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.blending.describe_recipe(sources)

A recipe in one line.

```pycon
>>> describe_recipe([parse_source("ada=2"), parse_source("grace=2")])
'50% ada, 50% grace'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.blending.parse_source(spec)

Read one source of a blend, written `model`, `model=2` or `model:register=2`.

A weight counts relative to the others; without one it is 1.

```pycon
>>> parse_source("ada:email.one=0.5")
{'model': 'ada', 'register': 'email.one', 'weight': 0.5}
>>> parse_source("ada=0")
Traceback (most recent call last):
    ...
penlike.base.PenlikeError: the weight in 'ada=0' must be a number above zero
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.blending.read_style(style, models)

Read what [`write_style()`](_autosummary/penlike.blending.html.md#penlike.blending.write_style) wrote, or `None` when `style` is a plain name.

```pycon
>>> read_style("ada:email.one+grace:document", ["ada", "grace"])
[('ada', 'email.one'), ('grace', 'document')]
>>> read_style("email.one", ["ada", "grace"]) is None
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.blending.shares(sources)

The weights as parts of one, whatever they sum to. Never rounded: rounding is for display.

```pycon
>>> shares([parse_source("ada=1e308"), parse_source("grace=1e308")])
Traceback (most recent call last):
    ...
penlike.base.PenlikeError: the weights are too large, or too far apart, to add up; use ...
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### penlike.blending.source_name(source)

A source as it is written in a recipe, without its weight.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.blending.split_count(n, parts)

Divide `n` examples by weight, with one for every source when there are enough.

```pycon
>>> split_count(5, [0.5, 0.5]), split_count(5, [0.95, 0.05]), split_count(1, [0.4, 0.6])
([3, 2], [4, 1], [0, 1])
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]

### penlike.blending.uncounted_lines(profile)

Which sources of a blended profile have too few texts to be averaged or checked against.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.blending.write_style(chosen)

The `style` that names one register for each source of a blend.

```pycon
>>> write_style([("ada", "email.one"), ("grace", "document")])
'ada:email.one+grace:document'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/penlike.data.html.md

# penlike.data

The skills and agents shipped with penlike, as package data.


# _autosummary/penlike.features.html.md

# penlike.features

Measure how a text is written: the cheap tier, standard library only.

[`measure()`](_autosummary/penlike.features.html.md#penlike.features.measure) turns one text into numbers and forms that describe its style and
say little about its topic: sentence and word lengths, punctuation rates, function
words, contractions, greetings and sign-offs, formatting habits, recurring word
sequences. The choice of features follows the stylometry literature (see
`misc/docs/research_report.md`): frequent and function words are the most robust
signal, punctuation and affix habits carry most of what character n-grams know,
and openings and closings are where an individual is most recognisable.

The word lists are English. On other languages the language-neutral features
(lengths, punctuation, formatting) still hold and the word-list rates read low.

```pycon
>>> m = measure("Hi Ada,\n\nI think it's fine. Shall we ship it?\n\nCheers,\nGrace")
>>> m["greeting"], m["signoff"], m["scalars"]["question_per_100w"] > 0
('Hi <name>,', 'Cheers,', True)
```

### Module Attributes

| [`FUNCTION_WORDS`](_autosummary/penlike.features.html.md#penlike.features.FUNCTION_WORDS)    | closed-class words whose rates depend on the writer and the register far more than on the topic.   |
|--------------------------------------------------------------------|----------------------------------------------------------------------------------------------------|
| [`SCALAR_FEATURES`](_autosummary/penlike.features.html.md#penlike.features.SCALAR_FEATURES)   | Rates and averages, one number per text.                                                           |
| [`PRESENCE_FEATURES`](_autosummary/penlike.features.html.md#penlike.features.PRESENCE_FEATURES) | Habits that a text either shows or does not.                                                       |

### Functions

| [`greeting_form`](_autosummary/penlike.features.html.md#penlike.features.greeting_form)(line)   | A greeting line with the names in it masked.                                         |
|------------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`measure`](_autosummary/penlike.features.html.md#penlike.features.measure)(text)         | Measure one text.                                                                    |
| [`sentences_of`](_autosummary/penlike.features.html.md#penlike.features.sentences_of)(text)    | Split prose into sentences; a hard-wrapped line break inside a paragraph is a space. |
| [`signoff_form`](_autosummary/penlike.features.html.md#penlike.features.signoff_form)(line)    | A closing line with the name in it, the reader's or the author's, masked.            |
| [`unsigned`](_autosummary/penlike.features.html.md#penlike.features.unsigned)(text)        | A text without the signature at its end; the closing formula stays.                  |
| [`words_of`](_autosummary/penlike.features.html.md#penlike.features.words_of)(text)        | The words of a text, lowercased.                                                     |

### penlike.features.FUNCTION_WORDS *= ('a', 'about', 'above', 'after', 'again', 'against', 'all', 'almost', 'also', 'although', 'always', 'am', 'among', 'an', 'and', 'another', 'any', 'anyone', 'anything', 'are', 'around', 'as', 'at', 'be', 'because', 'been', 'before', 'being', 'below', 'between', 'both', 'but', 'by', 'can', 'cannot', 'could', 'did', 'do', 'does', 'doing', 'done', 'down', 'during', 'each', 'either', 'enough', 'even', 'ever', 'every', 'everyone', 'everything', 'few', 'for', 'from', 'further', 'had', 'has', 'have', 'having', 'he', 'her', 'here', 'hers', 'herself', 'him', 'himself', 'his', 'how', 'however', 'i', 'if', 'in', 'into', 'is', 'it', 'its', 'itself', 'just', 'least', 'less', 'many', 'may', 'me', 'might', 'more', 'most', 'much', 'must', 'my', 'myself', 'neither', 'never', 'no', 'nobody', 'none', 'nor', 'not', 'nothing', 'now', 'of', 'off', 'often', 'on', 'once', 'one', 'only', 'onto', 'or', 'other', 'others', 'ought', 'our', 'ours', 'ourselves', 'out', 'over', 'own', 'perhaps', 'quite', 'rather', 'same', 'shall', 'she', 'should', 'since', 'so', 'some', 'someone', 'something', 'still', 'such', 'than', 'that', 'the', 'their', 'theirs', 'them', 'themselves', 'then', 'there', 'these', 'they', 'this', 'those', 'though', 'through', 'thus', 'to', 'too', 'toward', 'under', 'until', 'up', 'upon', 'us', 'very', 'was', 'we', 'were', 'what', 'whatever', 'when', 'where', 'whether', 'which', 'while', 'who', 'whom', 'whose', 'why', 'will', 'with', 'within', 'without', 'would', 'yet', 'you', 'your', 'yours', 'yourself')*

closed-class words whose rates depend on the writer and the
register far more than on the topic.

* **Type:**
  English function words

### penlike.features.PRESENCE_FEATURES *= ('has_greeting', 'has_signoff', 'has_list', 'has_heading', 'has_bold', 'has_code', 'has_link', 'has_dash', 'has_semicolon', 'has_exclamation', 'has_emoji')*

Habits that a text either shows or does not. A profile keeps the share of texts that do.

### penlike.features.SCALAR_FEATURES *= ('words', 'sentence_len_mean', 'sentence_len_sd', 'short_sentence_share', 'long_sentence_share', 'word_len_mean', 'long_word_share', 'paragraph_len_mean', 'lexical_diversity', 'function_word_share', 'comma_per_100w', 'semicolon_per_100w', 'colon_per_100w', 'dash_per_100w', 'parenthesis_per_100w', 'ellipsis_per_100w', 'exclamation_per_100w', 'question_per_100w', 'contraction_per_100w', 'first_singular_per_100w', 'first_plural_per_100w', 'second_person_per_100w', 'hedge_per_100w', 'intensifier_per_100w', 'allcaps_per_100w', 'emoji_per_100w', 'lowercase_start_share')*

Rates and averages, one number per text. `None` when the text is too short for it.

### penlike.features.greeting_form(line)

A greeting line with the names in it masked.

```pycon
>>> greeting_form("Hi Ada,"), greeting_form("Hi <name>,")
('Hi <name>,', 'Hi <name>,')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.features.measure(text)

Measure one text. Returns scalars, presence flags, forms and counters.

The result is JSON-ready. `scalars` holds one number per name in
[`SCALAR_FEATURES`](_autosummary/penlike.features.html.md#penlike.features.SCALAR_FEATURES) (or `None`), `presence` one boolean per name in
[`PRESENCE_FEATURES`](_autosummary/penlike.features.html.md#penlike.features.PRESENCE_FEATURES).

```pycon
>>> m = measure("We shipped it; nobody noticed. Odd, really odd!")
>>> m["n_words"], m["presence"]["has_semicolon"], m["scalars"]["exclamation_per_100w"]
(8, True, 12.5)
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.features.sentences_of(text)

Split prose into sentences; a hard-wrapped line break inside a paragraph is a space.

A newline is still a boundary at a blank line and before a list item, heading,
quote or table row.

```pycon
>>> sentences_of("It works. Does it? Yes!")
['It works.', 'Does it?', 'Yes!']
>>> sentences_of("one sentence wrapped\nacross lines. Next.\n\n- item")
['one sentence wrapped across lines.', 'Next.', '- item']
```

A sentence starts with a capital, a digit or a letter of a script without capitals.
A lower-case letter starts one only in a text whose writer mostly starts so:

```pycon
>>> sentences_of("ok. it's the cache, e.g. the old one. can you look?")
['ok.', "it's the cache, e.g. the old one.", 'can you look?']
>>> sentences_of("He asked why? and left. Nobody knew.")
['He asked why? and left.', 'Nobody knew.']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.features.signoff_form(line)

A closing line with the name in it, the reader’s or the author’s, masked.

```pycon
>>> signoff_form("Best, Quinn Avery"), signoff_form("Best Regards,")
('Best, <name>', 'Best Regards,')
>>> signoff_form("Thanks Ada!"), signoff_form("Thanks Again,")
('Thanks <name>!', 'Thanks Again,')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.features.unsigned(text)

A text without the signature at its end; the closing formula stays.

By rule, over the last four lines: what follows a closing formula goes when it starts
with a short line, and so does a name on the formula’s own line or alone at the end.
A name anywhere else in the text stays.

```pycon
>>> unsigned("It works.\n\nBest regards,\nQuinn Avery\nHarbour Office")
'It works.\n\nBest regards,'
>>> unsigned("It works.\n\nCheers, Quinn"), unsigned("Thanks!\nThe rest will follow on Monday.")
('It works.\n\nCheers,', 'Thanks!\nThe rest will follow on Monday.')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.features.words_of(text)

The words of a text, lowercased.

```pycon
>>> words_of("Don't Panic, it's fine.")
["don't", 'panic', "it's", 'fine']
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/penlike.mcp.html.md

# penlike.mcp

MCP over stdio: the same verbs, for local MCP clients.

Run `penlike-mcp` after `pip install 'penlike[mcp]'`. There is no second list of
verbs: the tools are [`penlike.tools.TOOLS`](_autosummary/penlike.tools.html.md#penlike.tools.TOOLS), minus those marked as reaching into
the host (gathering from arbitrary paths, deleting a model, linking skills), which
stay at the terminal. The data root is the server’s: `data_dir` is removed from
every tool’s schema. Point the server elsewhere with `PENLIKE_DATA_DIR`.

```pycon
>>> "brief" in tool_names(), "gather" in tool_names(), "install_skills" in tool_names()
(True, False, False)
```

### Functions

| [`main`](_autosummary/penlike.mcp.html.md#penlike.mcp.main)()       | Serve over stdio.                                                           |
|---------------------------------------------------------------|-----------------------------------------------------------------------------|
| [`mk_server`](_autosummary/penlike.mcp.html.md#penlike.mcp.mk_server)()  | A FastMCP server over the exposed verbs (not started).                      |
| [`tool_names`](_autosummary/penlike.mcp.html.md#penlike.mcp.tool_names)() | The verbs exposed over MCP: all of them but those that reach into the host. |

### penlike.mcp.main()

Serve over stdio. The `penlike-mcp` console script.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.mcp.mk_server()

A FastMCP server over the exposed verbs (not started).

### penlike.mcp.tool_names()

The verbs exposed over MCP: all of them but those that reach into the host.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]


# _autosummary/penlike.profile.html.md

# penlike.profile

Profiles: what a set of texts has in common, and how far a draft is from it.

A profile is built per register, never across registers: an average over a
person’s email and their technical writing describes neither. Every figure keeps
the number of texts it rests on, and a profile built on little text says so
(`provisional`).

Four operations:

- [`build_profile()`](_autosummary/penlike.profile.html.md#penlike.profile.build_profile) aggregates the measurements of many texts;
- [`blend_profiles()`](_autosummary/penlike.profile.html.md#penlike.profile.blend_profiles) combines the profiles of several sources, by weight;
- [`contrast()`](_autosummary/penlike.profile.html.md#penlike.profile.contrast) says what sets one profile apart from a reference;
- [`compare()`](_autosummary/penlike.profile.html.md#penlike.profile.compare) measures a draft against a profile and lists the discrepancies
  in words a writer can act on.

```pycon
>>> from penlike.features import measure
>>> texts = ["Short one. Very short.", "Another short one. Tiny.", "Small again. Yes."]
>>> profile = build_profile([measure(t) for t in texts], register="notes")
>>> profile["n_docs"], profile["provisional"], profile["scalars"]["sentence_len_mean"]["n"]
(3, True, 3)
```

### Module Attributes

| [`NORM_FORMAT`](_autosummary/penlike.profile.html.md#penlike.profile.NORM_FORMAT)     | The version of the stored figures.                                                                                                                     |
|------------------------------------------------------------------|--------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`DISTANCE`](_autosummary/penlike.profile.html.md#penlike.profile.DISTANCE)        | The distance that style vectors are compared with, recorded next to the figures it produced: thresholds set for one distance mean nothing for another. |
| [`LABELS`](_autosummary/penlike.profile.html.md#penlike.profile.LABELS)          | What each feature is called when speaking to a writer.                                                                                                 |
| [`VECTOR_FEATURES`](_autosummary/penlike.profile.html.md#penlike.profile.VECTOR_FEATURES) | every scalar but raw length (its logarithm is used, since length otherwise dominates), plus four structural habits.                                    |

### Functions

| [`blend_profiles`](_autosummary/penlike.profile.html.md#penlike.profile.blend_profiles)(sources)                          | Combine several profiles by weight into one that [`compare()`](_autosummary/penlike.profile.html.md#penlike.profile.compare) and [`render_profile()`](_autosummary/penlike.profile.html.md#penlike.profile.render_profile) take like any other.   |
|---------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| [`build_profile`](_autosummary/penlike.profile.html.md#penlike.profile.build_profile)(measurements, \*[, register, ...]) | Aggregate the measurements of a register's texts into its profile.                                                                                                                                       |
| [`compare`](_autosummary/penlike.profile.html.md#penlike.profile.compare)(measured, profile, \*[, norm, ...])      | Measure a draft against a register's profile and list what differs.                                                                                                                                      |
| [`contrast`](_autosummary/penlike.profile.html.md#penlike.profile.contrast)(profile, reference, \*[, top])          | What sets `profile` apart from `reference`: the largest differences, in both directions.                                                                                                                 |
| [`function_word_vector`](_autosummary/penlike.profile.html.md#penlike.profile.function_word_vector)(measured, norm)             | A text's function-word rates as z-scores against `norm`, or `None` if too short.                                                                                                                         |
| [`norm_is_current`](_autosummary/penlike.profile.html.md#penlike.profile.norm_is_current)(norm)                            | Whether stored figures were made by this version's features, word list and distance.                                                                                                                     |
| [`plain_number`](_autosummary/penlike.profile.html.md#penlike.profile.plain_number)(value, \*[, significant])           | A number as a reader writes it: never scientific notation, `significant` digits.                                                                                                                         |
| [`render_profile`](_autosummary/penlike.profile.html.md#penlike.profile.render_profile)(profile, \*[, differences])       | A profile as plain lines an agent can follow when writing.                                                                                                                                               |
| [`show_by_source`](_autosummary/penlike.profile.html.md#penlike.profile.show_by_source)(name, values)                     | One figure of each source of a blend, in the order the sources were given.                                                                                                                               |
| [`show_figure`](_autosummary/penlike.profile.html.md#penlike.profile.show_figure)(name, value)                         | A figure as a reader wants it: shares as percentages, counts and lengths as integers (to three digits when small), rates to two significant digits.                                                      |
| [`show_share`](_autosummary/penlike.profile.html.md#penlike.profile.show_share)(share)                                | A source's part of a blend, never rounded to nothing or to the whole.                                                                                                                                    |
| [`style_vector`](_autosummary/penlike.profile.html.md#penlike.profile.style_vector)(measured, norm)                     | A text's style vector: each feature as a clipped z-score against `norm`.                                                                                                                                 |
| [`vector_distance`](_autosummary/penlike.profile.html.md#penlike.profile.vector_distance)(a, b)                            | Root-mean-square difference between two style vectors.                                                                                                                                                   |

### penlike.profile.DISTANCE *= 'features-rms-z'*

The distance that style vectors are compared with, recorded next to the figures it
produced: thresholds set for one distance mean nothing for another.

### penlike.profile.LABELS *= {'allcaps_per_100w': 'all-capital words per 100 words', 'colon_per_100w': 'colons per 100 words', 'comma_per_100w': 'commas per 100 words', 'contraction_per_100w': 'contractions per 100 words', 'dash_per_100w': 'dashes per 100 words', 'ellipsis_per_100w': 'ellipses per 100 words', 'emoji_per_100w': 'emoji and emoticons per 100 words', 'exclamation_per_100w': 'exclamation marks per 100 words', 'first_plural_per_100w': 'we/us/our per 100 words', 'first_singular_per_100w': 'I/me/my per 100 words', 'function_word_share': 'share of function words', 'has_bold': 'bold text', 'has_code': 'code formatting', 'has_dash': 'dashes', 'has_emoji': 'emoji or emoticons', 'has_exclamation': 'exclamation marks', 'has_greeting': 'a greeting line', 'has_heading': 'headings', 'has_link': 'links', 'has_list': 'bulleted or numbered lists', 'has_semicolon': 'semicolons', 'has_signoff': 'a closing formula', 'hedge_per_100w': 'hedging words per 100 words', 'intensifier_per_100w': 'intensifiers per 100 words', 'lexical_diversity': 'variety of vocabulary', 'long_sentence_share': 'share of very long sentences (30 words or more)', 'long_word_share': 'share of long words (7 letters or more)', 'lowercase_start_share': 'share of sentences starting in lower case', 'paragraph_len_mean': 'words per paragraph', 'parenthesis_per_100w': 'parentheses per 100 words', 'question_per_100w': 'question marks per 100 words', 'second_person_per_100w': 'you/your per 100 words', 'semicolon_per_100w': 'semicolons per 100 words', 'sentence_len_mean': 'words per sentence', 'sentence_len_sd': 'spread of sentence lengths', 'short_sentence_share': 'share of very short sentences (5 words or fewer)', 'word_len_mean': 'letters per word', 'words': 'length in words'}*

What each feature is called when speaking to a writer.

### penlike.profile.NORM_FORMAT *= 2*

The version of the stored figures. It changes when their layout does, or how they are
counted (2: where a sentence starts, see [`penlike.features.sentences_of()`](_autosummary/penlike.features.html.md#penlike.features.sentences_of)).

### penlike.profile.VECTOR_FEATURES *= ('log_words', 'sentence_len_mean', 'sentence_len_sd', 'short_sentence_share', 'long_sentence_share', 'word_len_mean', 'long_word_share', 'paragraph_len_mean', 'lexical_diversity', 'function_word_share', 'comma_per_100w', 'semicolon_per_100w', 'colon_per_100w', 'dash_per_100w', 'parenthesis_per_100w', 'ellipsis_per_100w', 'exclamation_per_100w', 'question_per_100w', 'contraction_per_100w', 'first_singular_per_100w', 'first_plural_per_100w', 'second_person_per_100w', 'hedge_per_100w', 'intensifier_per_100w', 'allcaps_per_100w', 'emoji_per_100w', 'lowercase_start_share', 'has_greeting', 'has_signoff', 'has_list', 'has_code')*

every scalar but raw length (its
logarithm is used, since length otherwise dominates), plus four structural habits.

* **Type:**
  The features a text’s style vector is made of

### penlike.profile.blend_profiles(sources)

Combine several profiles by weight into one that [`compare()`](_autosummary/penlike.profile.html.md#penlike.profile.compare) and
[`render_profile()`](_autosummary/penlike.profile.html.md#penlike.profile.render_profile) take like any other.

`sources` holds `(label, share, profile)`, the shares summing to one. Averages
and shares of texts are combined as weighted means, and each keeps the figures it
came from. The spread is the sources’ own (pooled by weight), not the distance
between them, so a blend is checked as strictly as its sources are.

A source with too few texts to be checked against on its own is left out of the
averages, rather than making them unusable, and is named in `uncounted` (for
`figures` and for `habits`, which need more texts). When no source has enough,
all are averaged, and every `n` stays below what [`compare()`](_autosummary/penlike.profile.html.md#penlike.profile.compare) asks for.

What cannot be averaged is kept with its source’s name: greetings, closing formulas
and recurring word sequences. `conflicts` lists where the average describes
nobody: a `figure` outside the usual range (one spread) of every source, and a
`habit` that one source almost always has and another almost never. What only makes
sense against one author’s own texts (the function-word distance, the contrast with
their other registers) is left out. So are signatures, and the names in closing
formulas and word sequences: a blend is nobody’s name.

```pycon
>>> def of(mean):
...     stats = {"mean": mean, "sd": 1.0, "median": mean, "n": 20}
...     return {"n_docs": 20, "n_words": 3000, "scalars": {"sentence_len_mean": stats}}
>>> near = blend_profiles([("ada", 0.75, of(10.0)), ("grace", 0.25, of(12.0))])
>>> near["scalars"]["sentence_len_mean"]["mean"], near["conflicts"]["figures"]
(10.5, [])
>>> far = blend_profiles([("ada", 0.5, of(8.0)), ("grace", 0.5, of(24.0))])
>>> [c["feature"] for c in far["conflicts"]["figures"]]
['sentence_len_mean']
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.profile.build_profile(measurements, `*`, register='', norm=None, others=(), min_phrase_docs=3, max_phrases=40)

Aggregate the measurements of a register’s texts into its profile.

`norm` (from `build_norm()`) adds the register’s centroid and the
function-word calibration: how far the register’s own texts sit from it (the
ceiling for a draft) and how far texts of `others` registers sit (the floor).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.profile.compare(measured, profile, `*`, norm=None, threshold=2.0, min_words_for_rates=30)

Measure a draft against a register’s profile and list what differs.

A discrepancy is reported when the draft sits more than `threshold` of the
author’s own standard deviations from their average, when it shows a habit the
author almost never has, or lacks one they almost always have. Each comes with
the figures, so the next revision has something concrete to change.

The function-word distance, when both the draft and the profile are long enough,
is reported next to two references from the author’s own texts: how far they sit
from each other (`own`) and how far their other registers sit (`others`).

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.profile.contrast(profile, reference, `*`, top=8)

What sets `profile` apart from `reference`: the largest differences, in both directions.

Differences in averages are given in pooled standard deviations, differences in
habits as shares of texts, and function words as a ratio of rates.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]]

### penlike.profile.function_word_vector(measured, norm)

A text’s function-word rates as z-scores against `norm`, or `None` if too short.

This is the vector Cosine Delta compares. `norm` holds the mean and standard
deviation of each word’s rate over a population of texts.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.profile.norm_is_current(norm)

Whether stored figures were made by this version’s features, word list and distance.

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### penlike.profile.plain_number(value, `*`, significant=2)

A number as a reader writes it: never scientific notation, `significant` digits.

```pycon
>>> plain_number(0.01234), plain_number(12.34), plain_number(2840.0), plain_number(0)
('0.012', '12', '2800', '0')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.profile.render_profile(profile, `*`, differences=None)

A profile as plain lines an agent can follow when writing.

Figures are given as the author’s typical value and range, because a target
range is something a draft can be held to and a bare average is not.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.profile.show_by_source(name, values)

One figure of each source of a blend, in the order the sources were given.

```pycon
>>> show_by_source("has_list", {"ada": 0.0, "grace": 0.5})
'ada 0%, grace 50%'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.profile.show_figure(name, value)

A figure as a reader wants it: shares as percentages, counts and lengths as
integers (to three digits when small), rates to two significant digits.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.profile.show_share(share)

A source’s part of a blend, never rounded to nothing or to the whole.

```pycon
>>> show_share(0.667), show_share(0.00001), show_share(0.99999)
('67%', '<1%', '>99%')
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.profile.style_vector(measured, norm)

A text’s style vector: each feature as a clipped z-score against `norm`.

A feature the text is too short to have counts as average (zero).

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### penlike.profile.vector_distance(a, b)

Root-mean-square difference between two style vectors.

```pycon
>>> vector_distance([0.0, 0.0], [3.0, 4.0])
3.5355
```

* **Return type:**
  [`float`](https://docs.python.org/3/builtins/functions.html#float)


# _autosummary/penlike.routing.html.md

# penlike.routing

Registers: filing texts by situation, finding new ones, and routing a request to one.

A register is defined by the *situation* a text was written in (channel, who it
was for, reply or opening) and only then described by its language. So the first
key is situational and costs nothing to compute ([`situate()`](_autosummary/penlike.routing.html.md#penlike.routing.situate)). Language comes
second, as a check on that key: when the texts filed under one situation fall into
clearly separate groups, [`propose()`](_autosummary/penlike.routing.html.md#penlike.routing.propose) reports the groups so that a person can
name them. Named registers keep their identifier for good; nothing is renumbered
when more text arrives.

```pycon
>>> situate({"channel": "email", "audience": "one"})
'email.one'
>>> situate({"channel": "github", "reply": True})
'github.reply'
>>> situate({"channel": "document"})
'document'
```

### Module Attributes

| [`DEFAULT_LAM`](_autosummary/penlike.routing.html.md#penlike.routing.DEFAULT_LAM)            | How far (in root-mean-square z-scores) a text must be from every centre to start a group.   |
|-------------------------------------------------------------------------|---------------------------------------------------------------------------------------------|
| [`DEFAULT_MIN_SEPARATION`](_autosummary/penlike.routing.html.md#penlike.routing.DEFAULT_MIN_SEPARATION) | How far apart a group must stand, relative to its own spread, to be proposed.               |

### Functions

| [`dp_means`](_autosummary/penlike.routing.html.md#penlike.routing.dp_means)(vectors, \*, lam[, max_iter])            | Cluster vectors without fixing the number of clusters (DP-means).                                                                |
|----------------------------------------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------------------|
| [`excerpt`](_autosummary/penlike.routing.html.md#penlike.routing.excerpt)(doc, \*, words)                           | A contiguous passage of about `words` words from the middle of a long text.                                                      |
| [`has_style`](_autosummary/penlike.routing.html.md#penlike.routing.has_style)(registers, style)                       | Whether a register that holds texts answers to `style`, by the rule of [`route()`](_autosummary/penlike.routing.html.md#penlike.routing.route). |
| [`nearest`](_autosummary/penlike.routing.html.md#penlike.routing.nearest)(vector, centroids)                        | The closest centroid to a vector, and the distance to it.                                                                        |
| [`propose`](_autosummary/penlike.routing.html.md#penlike.routing.propose)(docs, vectors, \*[, lam, min_size, ...])  | Look inside each register for separate groups of texts that could be registers.                                                  |
| [`route`](_autosummary/penlike.routing.html.md#penlike.routing.route)(registers, docs, \*[, style, channel, ...]) | Choose the register for a piece of writing, and say why.                                                                         |
| [`select_exemplars`](_autosummary/penlike.routing.html.md#penlike.routing.select_exemplars)(docs, \*[, n, to, words, ...])   | Pick the texts to show as examples of a register.                                                                                |
| [`situate`](_autosummary/penlike.routing.html.md#penlike.routing.situate)(doc)                                      | The situational register of a document, from its metadata alone.                                                                 |

### penlike.routing.DEFAULT_LAM *= 1.25*

How far (in root-mean-square z-scores) a text must be from every centre to start a group.

### penlike.routing.DEFAULT_MIN_SEPARATION *= 1.6*

How far apart a group must stand, relative to its own spread, to be proposed.

### penlike.routing.dp_means(vectors, `*`, lam, max_iter=20)

Cluster vectors without fixing the number of clusters (DP-means).

A vector further than `lam` from every centre opens a new cluster; otherwise it
joins the nearest. One parameter, deterministic, and sequential by nature, which
is what registers that appear over time need.

```pycon
>>> dp_means([[0.0], [0.1], [5.0], [5.1]], lam=1.0)
[0, 0, 1, 1]
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]

### penlike.routing.excerpt(doc, `*`, words)

A contiguous passage of about `words` words from the middle of a long text.

The passage is whole paragraphs (whole sentences where one paragraph alone is
longer than the target), taken from the middle half of the text, because the
opening of a text is atypical of how the rest is written. Of the passages that
could be taken there, the one nearest the target length wins, and of those the
one nearest the middle. Returns the document with its text replaced by the
passage, `excerpt` set, and `of_words` the length of the whole; `None` when
the text has nothing to cut.

* **Return type:**
  [`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.routing.has_style(registers, style)

Whether a register that holds texts answers to `style`, by the rule of [`route()`](_autosummary/penlike.routing.html.md#penlike.routing.route).

```pycon
>>> has_style({"email.one": {"n_docs": 3}}, "one"), has_style({"email.one": {}}, "one")
(True, False)
```

* **Return type:**
  [`bool`](https://docs.python.org/3/builtins/functions.html#bool)

### penlike.routing.nearest(vector, centroids)

The closest centroid to a vector, and the distance to it.

```pycon
>>> nearest([0.0, 0.0], {"a": [0.0, 1.0], "b": [3.0, 3.0]})
('a', 0.7071)
```

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str) | [`None`](https://docs.python.org/3/builtins/constants.html#None), [`float`](https://docs.python.org/3/builtins/functions.html#float)]

### penlike.routing.propose(docs, vectors, `*`, lam=1.25, min_size=5, min_separation=1.6)

Look inside each register for separate groups of texts that could be registers.

Texts a person filed by hand are left alone. A group is proposed only when its
register holds at least two groups of `min_size` texts or more, and when the
group stands apart: the distance from its centre to the centre of the rest,
divided by the mean distance of its own texts to its centre, must reach
`min_separation`. Any set of texts can be cut in two; that ratio is what
tells a cut from a difference.

`lam` (how different a text must be to start a group), `min_size` and
`min_separation` are settings to adjust, not constants to trust. The defaults
were set on synthetic text; no published study validates values for personal
correspondence. A proposal is a question to a person, never a decision.

Each proposal names the texts, the features that set the group apart and whom
the texts were mostly for, which is what is needed to give it a name.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.routing.route(registers, docs, \*, style=None, channel=None, to=(), audience=None, reply=None, situate=<function situate>)

Choose the register for a piece of writing, and say why.

In order: the style that was named; the register the author has used most with
these readers; the register of the situation described (channel, audience,
reply); and last the register with the most text, reported as a fallback so
that nobody mistakes a guess for a match.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.routing.select_exemplars(docs, `*`, n=5, to=(), words=None, min_words=15, max_words=400, max_excerpts=3, excerpt_words=150)

Pick the texts to show as examples of a register.

Texts to the same readers come first. After that the choice is for *spread*, not
for similarity of topic to the task: one text per reader or thread in turn,
newest first, because examples narrow in topic pull the imitation toward their
content and away from the style. `words` prefers texts near a target length.

Texts longer than `max_words` are too long to show whole. When there is no text
short enough, up to `max_excerpts` of the long ones are shown as excerpts (see
[`excerpt()`](_autosummary/penlike.routing.html.md#penlike.routing.excerpt)) of about `words` (else `excerpt_words`) words, in the same order.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`Mapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Mapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]

### penlike.routing.situate(doc)

The situational register of a document, from its metadata alone.

Email is filed by how many people it was for, GitHub writing by whether it
opens a thread or answers in one, agent prompts and plain documents each under
one key. Any other channel is filed as `<channel>.<audience>`.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)


# _autosummary/penlike.screening.html.md

# penlike.screening

Screening: keeping machine-written text out of a model of a person. Optional.

A model of how someone writes should be built from what they wrote. Since late
2022 a share of what people send has been drafted or polished by a language
model, so a corpus can be screened before it is used. There are four tiers, and
what each costs is stated before anything runs:

| tier   | what it does and what it costs                                                                                                                                                                                            |
|--------|---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| date   | Keeps only texts dated before a cutoff. Free and instant. The most<br/>reliable of the four, because no detector is involved.                                                                                             |
| cheap  | `ductus` deterministic detectors: stock phrases, mechanical traces,<br/>sentence shapes, rhythm. No model, no network; milliseconds a text.                                                                               |
| heavy  | `ductus` model-based detectors (Fast-DetectGPT, Binoculars) on this<br/>machine. Needs torch and transformers, downloads small open models on<br/>first use, and takes processor time that is measured on a sample first. |
| agent  | An agent reads the texts and judges them. Costs model tokens in<br/>proportion to the corpus. Not run from here; see the penlike-source skill.                                                                            |

No detector is reliable on a single short text, and every one of them accuses
some human writing. A flagged text is excluded from the model, never deleted, and
can be put back. The honest default for a personal model is the `date` tier.

```pycon
>>> sorted(TIERS)
['agent', 'cheap', 'date', 'heavy']
>>> docs = [{"id": "a", "date": "2021-05-01T00:00:00+00:00", "text": "x", "words": 1},
...         {"id": "b", "date": "2024-05-01T00:00:00+00:00", "text": "y", "words": 1}]
>>> screen(docs, tier="date")["flagged"]
['b']
```

### Functions

| [`screen`](_autosummary/penlike.screening.html.md#penlike.screening.screen)(docs, \*[, tier, cutoff, run, sample, ...])   | Screen documents at one tier.   |
|-------------------------------------------------------------------------------------------------------|---------------------------------|

### penlike.screening.screen(docs, `*`, tier='date', cutoff='2022-11-30', run=False, sample=5, gauge=None)

Screen documents at one tier. Without `run` it only states the cost.

For the `cheap` and `heavy` tiers a plain call times the detector on
`sample` texts and extrapolates, so the length of the full run is known
before it starts. `gauge` replaces the detector (a function from text to a
mapping with a `label`); it is how tests run without ductus.

Returns `flagged` (document ids) and `findings` (per document) when the
screening ran, and the `plan` in every case.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]


# _autosummary/penlike.sourcers.html.md

# penlike.sourcers

Sourcers: where the writing comes from. Read-only, by construction.

A *sourcer* is a plain function. It takes references (paths, conversation
references, a login) and yields documents as dicts:

```default
def my_sourcer(*refs, since=None, until=None, limit=None, me=(), **options):
    yield {"text": "...", "date": "2021-03-04", "channel": "chat", "to": ["ada"]}
```

Only `text` is required. Every other field of [`penlike.base.DOC_FIELDS`](_autosummary/penlike.base.html.md#penlike.base.DOC_FIELDS) is
optional and improves what the model can do: `date` allows a cutoff, `to` and
`channel` decide the register, `is_self` separates the author from the people
they were talking with. `since` and `until` are hints a sourcer may use to
fetch less; the caller applies the window again, so ignoring them is safe. `limit`
is a hint too, of how many texts are wanted *after* the caller has dropped the ones it
does not keep: read lazily and go on, since the caller stops when it has enough.

The source is a seam: [`resolve_sourcer()`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.resolve_sourcer) accepts a built-in name, a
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

| [`SOURCERS`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.SOURCERS)   | The built-in sourcers, by the name used on the command line.   |
|-------------------------------------------------------------|----------------------------------------------------------------|

### Functions

| [`claude_sessions`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.claude_sessions)(\*refs[, drop_briefs, ...])        | What the author typed to a coding agent, from saved Claude Code session logs.                 |
|-----------------------------------------------------------------------------------------------------|-----------------------------------------------------------------------------------------------|
| [`correspond`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.correspond)(\*refs[, since, limit, me, registry])   | Conversations read through `correspond`, the facade over communication channels.              |
| [`files`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.files)(\*refs[, me])                                | Text files and folders of them (`.txt`, `.md`, `.rst`, `.html`, `.pdf`), and `.eml` messages. |
| [`github`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.github)(\*refs[, since, until, limit, kinds, run])  | What one GitHub user wrote: discussions, issues, pull requests and comments on them.          |
| [`history`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.history)(\*refs[, drop_commands, drop_briefs, ...]) | What the author typed to a coding agent, from Claude Code's prompt history, across machines.  |
| [`jsonl`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.jsonl)(\*refs, \*\*_)                               | JSON Lines files, one document per line: the interchange format for custom sources.           |
| [`mbox`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.mbox)(\*refs[, me])                                 | Mailbox archives in mbox format, such as a mail export from a webmail provider.               |
| [`page_doc`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.page_doc)(html, \*[, url, ref, drop_through, ...])  | A web page as a document: its main article only, with title and stated date.                  |
| [`requirements`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.requirements)()                                     | For each built-in sourcer: what it reads, and whether it can run here.                        |
| [`resolve_sourcer`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.resolve_sourcer)(source)                            | Find the sourcer a name refers to: built-in, `module:function`, or `file.py:function`.        |
| [`web`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.web)(\*refs[, join_pages, timeout, get, ...])       | Published web pages, by URL or from files listing URLs: the main article of each.             |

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
its main article, dated only when the page says so (see [`page_doc()`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.page_doc); the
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

Each page goes through [`page_doc()`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.page_doc) (site chrome removed, date only when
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
  (see [`page_doc()`](_autosummary/penlike.sourcers.html.md#penlike.sourcers.page_doc)).

* **Return type:**
  [`Iterator`](https://docs.python.org/3/library/collections.abc.html#collections.abc.Iterator)[[`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]]


# _autosummary/penlike.store.html.md

# penlike.store

Where models live, and the one object that reads and writes them.

Everything penlike learns about a writer is private: the documents, the measured
profiles, the notes. None of it belongs in a repository. It lives under the data
root, one folder per kind of data:

```default
<data root>/
    config/settings.json            the default model
    config/guide.md                 the author-choice guide: which model, when
    models/<name>/model.json        what the model is of, and on what basis
    models/<name>/docs.jsonl        the documents, one per line
    models/<name>/registers.json    the registers and their names
    models/<name>/profiles/<register>.json
    models/<name>/notes/<register>.md
    work/<name>/...                 batch files handed to reader agents
```

A blend is a model too: its `model.json` is the recipe (its sources and their weights),
and it has no other file but the notes on it.

The data root is the `data_dir` argument, else `$PENLIKE_DATA_DIR`, else
`~/.local/share/penlike` (`$XDG_DATA_HOME` and `%LOCALAPPDATA%` are honoured).

Code reaches files through a `MutableMapping` of relative path to text, so the local
folder can be swapped for any other store without touching the rest:

```pycon
>>> store = ModelStore("ada", files={})
>>> store.write_model({"name": "ada", "kind": "person"})
>>> store.write_docs([{"id": "1", "text": "Hello."}])
>>> store.read_model()["kind"], [d["id"] for d in store.read_docs()]
('person', ['1'])
>>> sorted(store.files)
['models/ada/docs.jsonl', 'models/ada/model.json']
```

### Functions

| [`data_dir`](_autosummary/penlike.store.html.md#penlike.store.data_dir)([data_dir])                          | The data root: the argument, else `$PENLIKE_DATA_DIR`, else the user data folder.   |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`guide`](_autosummary/penlike.store.html.md#penlike.store.guide)(\*[, data_dir, files])                  | The author-choice guide, `""` when none was ever written.                           |
| [`model_names`](_autosummary/penlike.store.html.md#penlike.store.model_names)(\*[, data_dir, files])            | The names of the models in the store, sorted.                                       |
| [`settings`](_autosummary/penlike.store.html.md#penlike.store.settings)(\*[, data_dir, files])               | The settings, `{}` when none were ever written.                                     |
| [`text_files`](_autosummary/penlike.store.html.md#penlike.store.text_files)(root)                              | A `dol` files store under `root`: `/`-separated keys, UTF-8 text values.            |
| [`write_guide`](_autosummary/penlike.store.html.md#penlike.store.write_guide)(text, \*[, data_dir, files])      | Replace the author-choice guide.                                                    |
| [`write_settings`](_autosummary/penlike.store.html.md#penlike.store.write_settings)(values, \*[, data_dir, files]) | Replace the settings.                                                               |

### Classes

| [`ModelStore`](_autosummary/penlike.store.html.md#penlike.store.ModelStore)(name, \*[, data_dir, files])   | One model's files: documents, registers, profiles and notes.   |
|--------------------------------------------------------------------------------------------|----------------------------------------------------------------|

### *class* penlike.store.ModelStore(name, `*`, data_dir=None, files=None)

Bases: [`object`](https://docs.python.org/3/builtins/functions.html#object)

One model’s files: documents, registers, profiles and notes.

`files` is the seam. The default is a local folder; any `MutableMapping` of
relative path to text works, which is how tests run without touching a disk.

#### batch_title(number='')

The first line of the model’s batch file `number` (how it starts, without one).

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

#### delete()

Delete every file of the model, its batch files included, and return how many.

Other files in its work folder stay: see [`work_keys()`](_autosummary/penlike.store.html.md#penlike.store.ModelStore.work_keys). When a deletion is
refused the others are still made, and `RemovalStopped` says what is left;
`model.json` goes last and then stays, so that the model is still listed.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### require()

Return self, or explain how to make the model when it does not exist.

* **Return type:**
  [`ModelStore`](_autosummary/penlike.store.html.md#penlike.store.ModelStore)

#### work_keys()

The files of the model’s work folder: its batch files, and any other file.

A batch file is told by its name and its first line; a file someone else put
there, even one named like a batch, is among the others, and so is one that
cannot be read. Hidden files, which the store does not list, are in neither.

* **Return type:**
  [`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)], [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]]

### penlike.store.data_dir(data_dir=None)

The data root: the argument, else `$PENLIKE_DATA_DIR`, else the user data folder.

```pycon
>>> data_dir("somewhere").is_absolute()
True
```

* **Return type:**
  [`Path`](https://docs.python.org/3/library/pathlib.html#pathlib.Path)

### penlike.store.guide(`*`, data_dir=None, files=None)

The author-choice guide, `""` when none was ever written.

The guide says which model to write with in which situation. It is prose, kept
by the person or by an agent on their behalf, and read before a model is chosen.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.store.model_names(`*`, data_dir=None, files=None)

The names of the models in the store, sorted.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.store.settings(`*`, data_dir=None, files=None)

The settings, `{}` when none were ever written.

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.store.text_files(root)

A `dol` files store under `root`: `/`-separated keys, UTF-8 text values.

Folders are made on write and never on read, and a delete is permanent.

* **Return type:**
  [`MutableMapping`](https://docs.python.org/3/library/collections.abc.html#collections.abc.MutableMapping)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.store.write_guide(text, `*`, data_dir=None, files=None)

Replace the author-choice guide.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.store.write_settings(values, `*`, data_dir=None, files=None)

Replace the settings.

* **Return type:**
  [`None`](https://docs.python.org/3/builtins/constants.html#None)


# _autosummary/penlike.tools.html.md

# penlike.tools

The verbs: every operation penlike offers, as plain functions returning JSON-ready dicts.

This module is the single list that the command line, the MCP server and the
shipped skills are all built from ([`TOOLS`](_autosummary/penlike.tools.html.md#penlike.tools.TOOLS)). It knows nothing about any of
them. Each verb returns a dict with `ok`, a one-line `summary` and usually a
`text` meant to be read.

The life of a model, in verbs:

```default
new -> gather -> screen (optional) -> build -> propose / register_add -> note
then, for every piece of writing:  brief -> (draft) -> check -> (revise)
```

A `blend` of built models is used in `brief`, `exemplars`, `route` and `check`
exactly where one model is.

```pycon
>>> files = {}
>>> new("ada", description="Ada's letters", files=files)["ok"]
True
>>> [m["name"] for m in models(files=files)["models"]]
['ada']
```

### Module Attributes

| [`KINDS`](_autosummary/penlike.tools.html.md#penlike.tools.KINDS)             | What a model can be a model of.                                                      |
|--------------------------------------------------------------------|--------------------------------------------------------------------------------------|
| [`BASES`](_autosummary/penlike.tools.html.md#penlike.tools.BASES)             | On what basis the texts may be used to imitate their author.                         |
| [`HIDDEN_PARAMETERS`](_autosummary/penlike.tools.html.md#penlike.tools.HIDDEN_PARAMETERS) | where the data lives, and `situate`, which loads a function from a module or a file. |
| [`TOOLS`](_autosummary/penlike.tools.html.md#penlike.tools.TOOLS)             | The single list every surface is built from.                                         |

### Functions

| [`host_mutating`](_autosummary/penlike.tools.html.md#penlike.tools.host_mutating)(fn)       | Mark a verb that reaches into the machine it runs on, beyond the data root.   |
|--------------------------------------------------------------------------|-------------------------------------------------------------------------------|
| [`without`](_autosummary/penlike.tools.html.md#penlike.tools.without)(func[, hidden]) | The same verb with `hidden` parameters removed from its signature.            |

### penlike.tools.BASES *= {'consent': 'the author agreed to be modelled', 'public': 'a published style or corpus, imitated as a style and not attributed to a person', 'self': 'the model is of the person building it'}*

On what basis the texts may be used to imitate their author.

### penlike.tools.HIDDEN_PARAMETERS *= ('data_dir', 'files', 'situate')*

where the
data lives, and `situate`, which loads a function from a module or a file.

* **Type:**
  Arguments that belong to the host, not to a caller on a remote surface

### penlike.tools.KINDS *= {'corpus': 'any set of texts, with or without known authors or readers', 'group': "several authors who share a style (a team, a sector, a house style); everyone's texts are kept", 'person': 'one author; only their own texts are kept, and readers and greetings matter'}*

What a model can be a model of. The kind changes what is kept and what is said.

### penlike.tools.TOOLS *= [<function models>, <function new>, <function blend>, <function use>, <function show>, <function remove>, <function sources>, <function gather>, <function docs>, <function exclude>, <function screen>, <function build>, <function registers>, <function propose>, <function register_add>, <function register_edit>, <function register_merge>, <function assign>, <function note>, <function notes>, <function guide>, <function guide_add>, <function route>, <function exemplars>, <function brief>, <function measure>, <function check>, <function batches>, <function install_skills>]*

The single list every surface is built from.

### penlike.tools.host_mutating(fn)

Mark a verb that reaches into the machine it runs on, beyond the data root.

Reading arbitrary paths, loading a sourcer from a file, deleting a model and
linking into an agent host are things the person at the terminal decides. A
remote surface leaves these verbs out.

### penlike.tools.without(func, hidden=('data_dir', 'files', 'situate'))

The same verb with `hidden` parameters removed from its signature.

A surface builds its arguments from the signature, so this is how the command
line leaves out the in-memory store and how a remote surface leaves out the
data root.

```pycon
>>> "files" in inspect.signature(without(models)).parameters
False
```


# ai-agents.html.md

# For AI agents

`penlike` ships artifacts for coding agents alongside its code. This page lists
them, says where each lives in the repository, and points at the
machine-readable copies of this documentation.

## Skills

Skills are folders holding a `SKILL.md` (the [Agent Skills](https://agentskills.io) format): a description that tells an agent when to use it and a body with the procedure. Install one into your agent with `gh skill` (any host: `--agent claude-code`, `copilot`, `cursor`, `codex`, `gemini`), or use the copy bundled in the wheel.

### `penlike`

Write or rewrite text so that it reads as a given author, group or corpus writes, using a penlike style model. Use when asked to “write like me”, “write this in my voice”, “make this sound like me”, “rewrite this the way I write”, “write like ”, “write this in  style”, “in my technical-writing register”, “half me, half ”, “translate this into my style”, or when a draft should match a house style or a corpus. Picks the right register for the situation (who it is for, which channel, reply or not), gets the measured profile, notes and examples with penlike brief, drafts, then checks the draft with penlike check and revises. The default model is the user’s own. For building or changing a model use penlike-model; for choosing and reading sources use penlike-source.

```bash
gh skill install addaix/penlike penlike --agent claude-code
```

Source: [`penlike/data/skills/penlike`](https://github.com/addaix/penlike/tree/HEAD/penlike/data/skills/penlike) (bundled with the pip package).

### `penlike-model`

Build, inspect, change or delete a penlike style model of how an author, a group or a corpus writes. Use when asked to “build a model of how I write”, “make a write-like-me model”, “model this author’s style”, “model our house style”, “learn my writing style from my emails”, “what registers do I have”, “name this register”, “split or merge these styles”, “blend these two styles”, “mix my style with X”, “add notes on how I write”, “update my style model with new texts”, “show my style model”, or “delete the model”. Covers making the model, building registers and profiles, finding and naming new registers, recording sourced notes with parallel penlike-reader agents, and how a person, a group and a corpus differ. Use penlike-source to choose and read the texts, and penlike to write with the finished model.

```bash
gh skill install addaix/penlike penlike-model --agent claude-code
```

Source: [`penlike/data/skills/penlike-model`](https://github.com/addaix/penlike/tree/HEAD/penlike/data/skills/penlike-model) (bundled with the pip package).

### `penlike-source`

Choose, read and filter the texts a penlike style model is built from, including writing a custom sourcer for an archive penlike cannot read yet. Use when asked “where should my style model get its texts”, “use my sent emails”, “use my GitHub discussions”, “use my old blog posts”, “model this essayist from their website”, “read these URLs”, “only texts from before 2023”, “read this mailbox export”, “import this Slack or chat export”, “make a sourcer for X”, “filter out AI-written text from my sources”, “screen my corpus for AI text”, “how much would it cost to screen”, or when penlike gather needs a source. Covers the built-in sourcers (files, web, jsonl, mbox, correspond, github, claude-sessions), public-basis corpora of published authors, the date cutoff that keeps machine-written text out, the custom sourcer contract, and optional screening with its cost tiers stated before anything runs.

```bash
gh skill install addaix/penlike penlike-source --agent claude-code
```

Source: [`penlike/data/skills/penlike-source`](https://github.com/addaix/penlike/tree/HEAD/penlike/data/skills/penlike-source) (bundled with the pip package).

The bundled skills are also on disk after `pip install penlike`, under the package’s `data/skills/` directory; link them into an agent without network access with `skill link-skills <that directory>`.

## Subagents

Subagents are Markdown files with a frontmatter (`name`, `description`, `tools`) and a system prompt as the body. Copy one into your project’s `.claude/agents/` (or your agent host’s equivalent) to delegate the task it describes.

### `penlike-reader`

Parallel reading worker for the penlike-model skill. Reads one batch file of an author’s own texts and returns evidence rows (dimension, observation, short quote, doc id, date) about how the author writes. Returns rows only, never a summary, never personality labels or sensitive categories, and nothing about the people the author wrote to. Spawn several at once, one batch file each, all with the same instruction.

Source: [`penlike/data/agents/penlike-reader.md`](https://github.com/addaix/penlike/tree/HEAD/penlike/data/agents/penlike-reader.md); tools: `Read, Grep, Glob`.

## Instruction files

Files agents read before working in this repository.

- [`.claude/CLAUDE.md`](https://github.com/addaix/penlike/tree/HEAD/.claude/CLAUDE.md): read by Claude Code

## Machine-readable documentation

This site publishes the same documentation in forms that fit an agent’s context window:

- [`llms.txt`](https://addaix.github.io/penlike/llms.txt): an index of every page with a one-line description ([llms.txt](https://llmstxt.org) format)
- [`penlike.md`](https://addaix.github.io/penlike/penlike.md): the whole documentation as one Markdown file
- `<page>.html.md`: a rendered Markdown twin of every page, advertised from each page’s `<head>` with `<link rel="alternate" type="text/markdown">`
- [`objects.inv`](https://addaix.github.io/penlike/objects.inv): the Sphinx inventory: a symbol-to-URL index (`sphobjinv convert plain objects.inv -`)


# about-this-build.html.md

# About this build

This documentation was built on **2026-12-30 11:41 UTC** from commit 3d11857 on branch main, for **penlike 0.0.19** (from pyproject.toml).

#### NOTE
Nothing suggests a mismatch: the tree was clean at the commit above, and the documented version is the one on PyPI.

## Source

|                     |                                          |
|---------------------|------------------------------------------|
| Commit              | 3d1185753313e032d4f1a695894bd27e535a1407 |
| Branch              | main                                     |
| Tags at this commit | none                                     |
| Working tree        | clean                                    |
| Remote              | https://github.com/addaix/penlike        |

## Continuous integration

|              |                                                                               |
|--------------|-------------------------------------------------------------------------------|
| Repository   | addaix/penlike                                                                |
| Run          | 52742198155                                                                   |
| Ref          | refs/heads/main                                                               |
| Event commit | 3d1185753313e032d4f1a695894bd27e535a1407 (in the history of the built commit) |

## Tools

|          |         |
|----------|---------|
| epythet  | 0.2.36  |
| Sphinx   | 9.1.1   |
| docutils | 0.22.4  |
| Python   | 3.12.16 |

## Configuration as resolved

|               |                             |
|---------------|-----------------------------|
| theme         | auto (Sphinx theme shibuya) |
| accent        | #814a00                     |
| api_generator | autosummary                 |
| ignore        | tests/, scrap/, examples/   |
| agent_outputs | true                        |
| aggregates    | md                          |
| ai_artifacts  | true                        |

## Package on PyPI

Latest release: 0.0.19, the same as the documented version.

## Reproduce

```bash
git clone https://github.com/addaix/penlike && cd penlike
git checkout 3d1185753313e032d4f1a695894bd27e535a1407
pip install "epythet==0.2.36"
epythet quickstart . --ignore tests/ scrap/ examples/
```

The same data, for machines: build_info.json (schema version 1).


