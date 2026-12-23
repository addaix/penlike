# penlike v1: design record

Written 2026-09-28, before the first release. The research behind the choices is in [research_report.md](research_report.md).

## Objective

penlike models **how an author writes** so that an agent can write in that style. The author may be one person, a group or a corpus. The default author is the user.

It does one thing: style emulation. It is not a detector of machine-written text, not a tool for removing machine-writing tells, and not a model of readers.

## penlike and acquaint: two questions, composed

| | acquaint | penlike |
|---|---|---|
| Question | how to talk **to** X | how to talk **like** Y |
| Models | the audience | the author |
| Its record says | what to say and avoid, how this reader wants to be addressed | how this writer sounds, in each situation they write in |

Neither absorbs the other. They meet in one case, "write to X, like Y": Y's voice, adjusted for X as a reader. There penlike supplies the voice and acquaint the audience adjustment. The rule when they disagree: the reader's needs decide what is said and how much; the author's model decides how it sounds. The `penlike` skill states this and hands over to the `acquaint-write` skill when acquaint is installed. penlike does not import acquaint.

What each existing package is used for:

| Package | Relation | How |
|---|---|---|
| acquaint | composed with, at the skill level | the `penlike` skill routes to `acquaint-write` for the reader; no code dependency |
| correspond | the source seam for communication channels | the `correspond` sourcer wraps `correspond.read`; optional extra |
| ductus | optional screening of a corpus for machine-written text | the `cheap` and `heavy` tiers call `ductus.gauge`; optional extra |
| py2mcp | the MCP surface | `penlike.mcp`, optional extra |
| dol | the store | models are read and written through a `MutableMapping` |
| cw | the command line | built from the one list of verbs |

The method of acquaint's profile extraction (parallel readers, one shared brief, evidence rows, no personality labels) is reused as a method: the `penlike-reader` agent follows the same discipline, pointed at the author's own writing.

## The seam table

| # | Seam | v1 default | Replacement that exists |
|---|---|---|---|
| 1 | where texts come from: `source` in `gather` | six sourcers on the standard library and the `gh` tool | `correspond` (in the fleet); any `module:function` or `file.py:function` |
| 2 | where models live: `files` on every verb | a `dol` files store under the user data folder | any `MutableMapping`, such as `s3dol` |
| 3 | how a text is filed: `situate` in `build` | channel, audience size and reply, from metadata | register classifiers on Hugging Face (X-GENRE, TurkuNLP), an agent |
| 4 | how a corpus is screened: `gauge` in `screening.screen` | the date cutoff, which needs no detector | `ductus` (in the fleet) |
| 5 | what a register is contrasted with: `reference` in `build` | the author's other registers | another penlike model (a group, a population) |

```
Surface for v1: shipped skills, over the command line. MCP is built as well, since it is one short module over the same list.
NOT seams:      feature extraction, example selection, profile rendering, the clustering rule. Written directly, on purpose.
```

Seam candidates, left as direct code until a replacement is wanted: syntactic features through spaCy, a style embedding as the distance and as a further check, a fine-tuned or local generation back end.

So that those can be added without a silent break, the stored figures carry their own description: a format number, the name of the distance (`features-rms-z`), the list of features and the list of function words. A model whose figures were made differently refuses to brief and asks for a rebuild. The thresholds of `propose` are in units of that distance; a different distance will need its own defaults.

## Would each surface need the core to change?

| Surface | Answer |
|---|---|
| Command line | built. It forced list arguments in place of variadic ones. |
| MCP | built. It forced the same, and hiding `data_dir`. Verbs that reach into the host (`gather`, `remove`, `batches`, `install_skills`) are left out. |
| Skills | built; the primary surface. Every verb has a name and a sentence that says when to use it. |
| HTTP | no change needed: verbs take and return JSON, and hold no state between calls. Not built. |
| Frontend | no change needed for the same reason. Not built. |

## What v1 is

```
penlike new me && penlike gather me jsonl corpus.jsonl && penlike build me \
  && penlike brief --like me --channel email --to ada@example.org \
  && penlike check draft.md --like me --style email.one
```

returns a brief with a measured profile and examples, and a list of what in the draft differs from the author. This command is `tests/test_surfaces.py::test_the_one_command_path`.

## Decisions and their reasons

1. **A model is three things**: a measured profile, notes, and examples. The literature finds that each is visible to a different judge, and that examples alone let the output drift to a generic register.
2. **Profiles are per register.** There is no whole-person profile used for writing, because an average over registers describes none of them.
3. **The register key is situational.** Language is used to describe a register and to question the filing, not to define it.
4. **A proposal is a question.** The clustering proposes; a person names. Named registers keep their identifiers through every rebuild.
5. **Examples are chosen for spread**, readers first, and not for similarity of topic to the task.
6. **`check` reports discrepancies with figures**, and one distance calibrated on the author's own texts. It returns no single score and makes no claim that a text would pass for the author's.
7. **No cutoff is applied silently.** Every `gather` reports how many texts are dated in the era of language models; the user decides.
8. **Screening states its cost first** and excludes texts without deleting them.
9. **Every model records its basis** (self, consent, public), and the brief carries the responsible-use text.
10. **The word lists are English.** On other languages the language-neutral features hold and the word-list rates read low. Stated in the module and the README.

## Blending, added December 2026

A blend mixes two or more models by weight and is used where one model is used.

1. **A recipe, not a copy.** A blend is a model of kind `blend` whose `model.json` holds its sources, their weights and nothing derived. It is recomputed at each use, which measures nothing again: it reads the sources' stored profiles. So there is no second copy of private text or figures, no staleness to track, and a removed source is an error, never a silent change of weights. The recipe keeps when each source was made, so another model that later takes the name is not adopted.
2. **Registers are routed per source**, because a register belongs to one author. The result is written `me:email.one+house-style:document`, which `--style` takes back, so the check uses the registers of the brief.
3. **Code combines figures; it does not combine prose.** Means, medians and shares of texts are averaged by weight. Notes are shown whole, attributed, heaviest source first. Whether two notes contradict each other is a judgement about meaning, so it is left to the agent that reads them, with a fixed rule for settling it: between sourced observations the first wins, a hypothesis never wins over an observation, and the user is told.
4. **The spread of a blend is its sources' own spread**, pooled. Counting the distance between the sources as spread would make the check more lenient the worse the sources fit together.
5. **An average nobody writes is reported.** The test is the range a brief already prints: when the blended figure is outside one spread of every source's mean, no source usually writes that way. For habits, which one text either shows or not, the test is that `check` would hold the two sources to opposite rules.
6. **The function-word distance is not blended.** Each author's is scored against that author's own texts, so the scales differ. `check` gives one distance per source.
7. **Every source's basis holds.** `self`, `consent` and `public` ask for different things (the author's approval, the limits of what they agreed to, no attribution to a person), so there is no strictest one that covers the others. A blend's basis is the list, and the brief states each condition. The result is treated as an author's own only when every source is that one author: the same model, or models that share an address in `me`.
8. **Nobody's signature is lent.** Signatures are left out of the profile, and removed by rule from the end of each example and from closing formulas and word sequences. A name inside the body of an example stays.
9. **A thin source is left out of the figures, not out of the blend.** With too few texts to check a draft against (5 for figures, 10 for habits), a source is not averaged and is named in the brief and the check; its notes and examples still count. Taking the smallest number of texts for the whole blend would let one thin source silence the check. When every source is thin the check does not pass.
10. **A blend of blends is refused.** Name the sources instead; nested weights are easy to misread.

## What the review before release changed

An independent review, briefed to refute the release, found two blocking faults and both were fixed before the first version: a register name taken from a sourcer or from a custom `situate` was used as a file name unchecked, and `build(situate=)`, which loads a function from a file, was reachable over MCP. Register names are now validated wherever they enter, and `situate` is hidden on remote surfaces. It also found that naming a finer register emptied its parent, that quote stripping both leaked and over-cut, and that stored figures had no version. Each has a test in `tests/`.

Known and accepted: `propose` shows whom the texts of a group were mostly for, with addresses, because that is what a person needs to name the group. It is the user's own data, shown to the user's own agent.

## Privacy

A model of a real writer is private data, and so is everything derived from it. It lives under the user data folder. The repository holds only invented text: `tests/corpus.py` is a fictional author, and `tests/test_no_private_data.py` fails the build on an address outside the placeholder domains, a home path, or a model file in the tree. The sdist is built from an allowlist.

## Cut from v1, by name

- Syntactic and Biber-style features (spaCy, `pybiber`, `biberplus`).
- Style and authorship embeddings as a distance and as a check (StyleDistance, LUAR).
- Tie strength and hierarchy as continuous variables in the register key.
- A shipped population baseline.
- Automated trial-error-explain note generation.
- Sourcers for chat services: better placed in `correspond` as channels.
- Languages other than English for the word lists.
