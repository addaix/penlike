"""The verbs: every operation penlike offers, as plain functions returning JSON-ready dicts.

This module is the single list that the command line, the MCP server and the
shipped skills are all built from (:data:`TOOLS`). It knows nothing about any of
them. Each verb returns a dict with ``ok``, a one-line ``summary`` and usually a
``text`` meant to be read.

The life of a model, in verbs::

    new -> gather -> screen (optional) -> build -> propose / register_add -> note
    then, for every piece of writing:  brief -> (draft) -> check -> (revise)

A ``blend`` of built models is used in ``brief``, ``exemplars``, ``route`` and ``check``
exactly where one model is.

>>> files = {}
>>> new("ada", description="Ada's letters", files=files)["ok"]
True
>>> [m["name"] for m in models(files=files)["models"]]
['ada']
"""

from __future__ import annotations

import functools
import inspect
import json
import os
import re
import shlex
import warnings as _warnings
from collections import Counter
from collections.abc import Generator, Mapping, MutableMapping, Sequence
from contextlib import suppress
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from penlike import routing as _registers
from penlike import screening as _screen
from penlike import sourcers as _sources
from penlike.base import AI_ERA_START, PenlikeError, normalize_doc, parse_date
from penlike.blending import (
    BLEND,
    conflict_lines,
    describe_recipe,
    parse_source,
    read_style,
    shares,
    source_name,
    split_count,
    uncounted_lines,
    write_style,
)
from penlike.features import measure as _measure
from penlike.features import unsigned
from penlike.profile import (
    blend_profiles,
    build_norm,
    build_profile,
    norm_is_current,
    plain_number,
    show_figure,
    show_share,
    compare,
    contrast,
    render_profile,
    style_vector,
)
from penlike.store import (
    ModelStore,
    check_name,
    data_dir as _data_dir,
    model_names,
    unreadable_folders,
    settings,
    write_settings,
    guide as _read_guide,
    write_guide as _write_guide,
)

__all__ = [
    "HIDDEN_PARAMETERS",
    "KINDS",
    "BASES",
    "TOOLS",
    "host_mutating",
    "without",
]

#: What a model can be a model of. The kind changes what is kept and what is said.
KINDS = {
    "person": "one author; only their own texts are kept, and readers and greetings matter",
    "group": "several authors who share a style (a team, a sector, a house style); everyone's texts are kept",
    "corpus": "any set of texts, with or without known authors or readers",
}
#: On what basis the texts may be used to imitate their author.
BASES = {
    "self": "the model is of the person building it",
    "consent": "the author agreed to be modelled",
    "public": "a published style or corpus, imitated as a style and not attributed to a person",
}
#: What each basis asks of a text written in a blend. They are different conditions, not
#: degrees of one, so none stands in for another and a blend keeps every one it has.
_CONDITIONS = {
    "self": "the model is of the person who built it; they approve what is written with their style",
    "consent": "the author agreed to be modelled; keep to what they agreed to, and ask them "
    "before going beyond it",
    "public": "a published style; imitate it as a style and attribute the text to no person",
    "not recorded": "nobody wrote down why this author may be imitated; ask before using the text",
}
#: Arguments that belong to the host, not to a caller on a remote surface: where the
#: data lives, and ``situate``, which loads a function from a module or a file.
HIDDEN_PARAMETERS = ("data_dir", "files", "situate")
#: The reserved register for notes that hold in every register.
GENERAL = "general"
_NORM = "_all"
_RESPONSIBLE_USE = (
    "Responsible use: write in this style only for its author or with their agreement. "
    "Do not present the result as written by a person who did not write or approve it, "
    "and follow your model provider's usage policy."
)


def host_mutating(fn):
    """Mark a verb that reaches into the machine it runs on, beyond the data root.

    Reading arbitrary paths, loading a sourcer from a file, deleting a model and
    linking into an agent host are things the person at the terminal decides. A
    remote surface leaves these verbs out.
    """
    fn.mutates_host = True
    return fn


def without(func, hidden=HIDDEN_PARAMETERS):
    """The same verb with ``hidden`` parameters removed from its signature.

    A surface builds its arguments from the signature, so this is how the command
    line leaves out the in-memory store and how a remote surface leaves out the
    data root.

    >>> "files" in inspect.signature(without(models)).parameters
    False
    """
    hidden = set(hidden)
    signature = inspect.signature(func)

    @functools.wraps(func)
    def verb(*args, **kwargs):
        return func(*args, **kwargs)

    verb.__signature__ = signature.replace(
        parameters=[p for p in signature.parameters.values() if p.name not in hidden]
    )
    return verb


def _store(model: str | None, *, data_dir: Any, files: Any, blends: bool = False) -> ModelStore:
    """The store of the model asked for, or of the default one.

    A blend has no texts and no registers, so a verb that works on those refuses it;
    ``blends`` is for the verbs that take one.
    """
    name = model or settings(data_dir=data_dir, files=files).get("default_model")
    if not name:
        names = model_names(data_dir=data_dir, files=files)
        if len(names) == 1:
            name = names[0]
        elif not names:
            raise PenlikeError("there are no models yet. Make one with: penlike new me")
        else:
            raise PenlikeError(
                f"which model? There are {len(names)}: {', '.join(names)}. Name one, or "
                "set a default with: penlike use <model>"
            )
    store = ModelStore(name, data_dir=data_dir, files=files).require()
    recipe = _recipe(store)
    if recipe and not blends:
        raise PenlikeError(
            f"{name!r} is a blend: it has no texts, registers or profile of its own. Do this "
            f"on one of its sources: {', '.join(dict.fromkeys(s['model'] for s in recipe))}"
        )
    return store


def _recipe(store: ModelStore) -> list[dict[str, Any]]:
    """The sources of a blend; empty for any other model."""
    meta = store.read_model()
    return meta["sources"] if meta.get("kind") == BLEND else []


def _source_store(source: Mapping[str, Any], *, data_dir: Any, files: Any) -> ModelStore:
    """The store of one source of a blend: a model that exists and is not itself a blend."""
    store = ModelStore(source["model"], data_dir=data_dir, files=files).require()
    if _recipe(store):
        raise PenlikeError(
            f"{store.name!r} is itself a blend ({describe_recipe(_recipe(store))}); name its "
            "sources instead"
        )
    if "created" in source and source["created"] != store.read_model().get("created"):
        raise PenlikeError(
            f"the model now named {store.name!r} is not the one the blend was made from; that "
            "one was removed. To blend the new one, write the recipe again with: penlike blend"
        )
    return store


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _live(docs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [doc for doc in docs if not doc.get("excluded")]


# -- models --------------------------------------------------------------------------


def models(*, data_dir: str | None = None, files: MutableMapping | None = None) -> dict:
    """List the models in the store, with what each is a model of."""
    default = settings(data_dir=data_dir, files=files).get("default_model")
    found = []
    for name in model_names(data_dir=data_dir, files=files):
        store = ModelStore(name, data_dir=data_dir, files=files)
        meta = store.read_model()
        recipe = _recipe(store)
        found.append(
            {
                "name": name,
                "kind": meta.get("kind"),
                **({"sources": recipe} if recipe else {}),
                "description": meta.get("description", ""),
                "documents": meta.get("n_docs", 0),
                "registers": len([r for r in store.read_registers().values() if r.get("n_docs")]),
                "default": name == default,
            }
        )
    lines = [
        f"{'*' if m['default'] else ' '} {m['name']}  ("
        + (
            f"blend: {describe_recipe(m['sources'])}"
            if m.get("sources")
            else f"{m['kind']}, {m['documents']} texts, {m['registers']} registers"
        )
        + f")  {m['description']}"
        for m in found
    ]
    text = "\n".join(lines) if lines else "No models yet. Make one with: penlike new me"
    return {"ok": True, "summary": f"{len(found)} model(s)", "models": found, "text": text}


def new(
    model: str,
    *,
    kind: str = "person",
    description: str = "",
    basis: str = "self",
    me: list[str] | None = None,
    default: bool = False,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Make an empty model.

    ``kind`` is person, group or corpus. ``basis`` records why the texts may be
    imitated: self, consent or public. ``me`` lists the author's own addresses and
    handles, used to tell their texts from their correspondents'. The first model
    made becomes the default.
    """
    if kind not in KINDS:
        raise PenlikeError(f"kind must be one of {', '.join(KINDS)}; got {kind!r}")
    if basis not in BASES:
        raise PenlikeError(
            f"basis must be one of {', '.join(BASES)}; got {basis!r}. It records on what "
            "ground this writer may be imitated"
        )
    check_name(model)
    store = ModelStore(model, data_dir=data_dir, files=files)
    if store.exists():
        raise PenlikeError(f"a model named {model!r} already exists; see: penlike show {model}")
    store.write_model(
        {
            "name": model,
            "kind": kind,
            "description": description,
            "basis": basis,
            "me": [m.lower() for m in (me or [])],
            # Fine enough to tell this model from another made later under its name.
            "created": datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            "n_docs": 0,
            "gathered": [],
        }
    )
    current = settings(data_dir=data_dir, files=files)
    made_default = default or not current.get("default_model")
    if made_default:
        write_settings({**current, "default_model": model}, data_dir=data_dir, files=files)
    return {
        "ok": True,
        "summary": f"made the {kind} model {model!r}"
        + (" (now the default)" if made_default else ""),
        "model": model,
        "text": f"Made {model!r}. Next, give it texts: penlike gather {model} <source> <references>",
    }


def blend(
    model: str,
    sources: list[str],
    *,
    description: str | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Make a blend of two or more models, or change the weights of one.

    Each of ``sources`` is ``model``, ``model=weight`` or ``model:register=weight``.
    Weights count relative to each other (``me=2 house=1`` is two thirds and one third).
    Naming a register keeps that source on it; otherwise each source is routed by the
    situation, like a model on its own. One model may appear twice, with two registers.

    Only the recipe is saved. The blend is worked out from its sources at each use, so it
    follows them when they are rebuilt. Write with it as with any model:
    ``brief --like <blend>``.
    """
    check_name(model)
    store = ModelStore(model, data_dir=data_dir, files=files)
    before = _recipe(store)
    if store.exists() and not before:
        raise PenlikeError(f"{model!r} is a model with texts, not a blend; choose another name")
    recipe = [parse_source(spec) for spec in sources]
    for source in recipe:
        origin = _source_store(source, data_dir=data_dir, files=files)
        try:
            _built(origin)
        except PenlikeError as error:
            raise PenlikeError(f"cannot blend {origin.name!r} yet: {error}") from None
        source["created"] = origin.read_model().get("created")
        if source["register"]:
            source["register"] = _registers.route(
                origin.read_registers(), (), style=source["register"]
            )["register"]
    if len(recipe) < 2:
        raise PenlikeError(
            "a blend needs two sources or more; to write like one model, name it: "
            "penlike brief --like <model>"
        )
    pinned: dict[str, list[str | None]] = {}
    for source in recipe:
        pinned.setdefault(source["model"], []).append(source["register"])
    for name, chosen in pinned.items():
        if len(chosen) > 1 and (None in chosen or len(set(chosen)) < len(chosen)):
            raise PenlikeError(
                f"{name!r} is given twice; each time must name a different register, "
                f"as in {name}:email.one"
            )
    described = describe_recipe(recipe)  # refuses weights that do not add up
    meta = store.read_model()
    store.write_model(
        {
            "name": model,
            "kind": BLEND,
            "description": meta.get("description", "") if description is None else description,
            "sources": recipe,
            "created": meta.get("created") or _now(),
            "changed": _now(),
        }
    )
    summary = f"{'changed' if before else 'made'} the blend {model!r}: {described}"
    if before:
        summary += f" (was {describe_recipe(before)})"
    return {
        "ok": True,
        "summary": summary,
        "model": model,
        "sources": recipe,
        "text": f"{summary}\nNext: penlike brief --like {model}, which also says where the "
        "sources are too far apart to average",
    }


def use(model: str, *, data_dir: str | None = None, files: MutableMapping | None = None) -> dict:
    """Make a model the default, the one meant by "write like me"."""
    ModelStore(model, data_dir=data_dir, files=files).require()
    current = settings(data_dir=data_dir, files=files)
    write_settings({**current, "default_model": model}, data_dir=data_dir, files=files)
    return {"ok": True, "summary": f"{model!r} is now the default model", "model": model}


def show(
    model: str | None = None,
    *,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Show one model: what it is of, where its texts came from, and its registers."""
    store = _store(model, data_dir=data_dir, files=files, blends=True)
    if _recipe(store):
        return _show_blend(store, data_dir=data_dir, files=files)
    meta, records = store.read_model(), store.read_registers()
    docs = store.read_docs()
    excluded = Counter(doc["excluded"] for doc in docs if doc.get("excluded"))
    lines = [
        f"{meta['name']}: a {meta['kind']} model ({KINDS[meta['kind']]})",
        f"basis: {meta.get('basis')} ({BASES.get(meta.get('basis'), '')})",
        f"texts: {len(_live(docs))} in use, {sum(excluded.values())} excluded",
    ]
    if meta.get("description"):
        lines.insert(1, meta["description"])
    for reason, count in excluded.most_common():
        lines.append(f"  excluded, {reason}: {count}")
    if not meta.get("built"):
        lines.append(f"not built yet; run: penlike build {meta['name']}")
    lines += ["", _register_lines(records)]
    return {
        "ok": True,
        "summary": f"{meta['name']}: {len(_live(docs))} texts, {len(records)} registers",
        "model": {k: v for k, v in meta.items() if k not in ("me", "gathered")},
        "registers": records,
        "text": "\n".join(lines),
    }


def _show_blend(store: ModelStore, *, data_dir: Any, files: Any) -> dict:
    meta, recipe = store.read_model(), _recipe(store)
    lines = [f"{store.name}: a blend, worked out from its sources at each use"]
    if meta.get("description"):
        lines.append(meta["description"])
    found = []
    for source, share in zip(recipe, shares(recipe)):
        basis = problem = None
        try:
            origin = _source_store(source, data_dir=data_dir, files=files)
            basis = _basis(origin.read_model())
            _built(origin)
        except PenlikeError as error:
            problem = str(error)
        found.append({**source, "share": share, "basis": basis, "problem": problem})
        lines.append(
            f"  {show_share(share)} {source_name(source)}, basis: "
            + (f"{basis} ({_CONDITIONS[basis]})" if basis else "unknown")
        )
        if problem:
            lines.append(f"      cannot be used: {problem}")
    bases = list(dict.fromkeys(s["basis"] or "unknown" for s in found))
    lines.append(f"basis of the blend: {', '.join(bases)}. Every source's condition holds")
    return {
        "ok": not any(s["problem"] for s in found),
        "summary": f"{store.name}: a blend of {describe_recipe(recipe)}",
        "model": {**meta, "basis": bases},
        "sources": found,
        "registers": {},
        "text": "\n".join(lines),
    }


def _basis(meta: Mapping[str, Any]) -> str:
    """The basis a model records, or that it records none."""
    return meta["basis"] if meta.get("basis") in BASES else "not recorded"


def _models_using(store: ModelStore) -> tuple[list[str], list[str], list[str]]:
    """The blends that have this model as a source, the models that have it as their
    reference, and the models that could not be read.

    A removal asks this for its report only, so whatever is wrong with another model (a
    half-written file, a folder with an impossible name) is reported and stops nothing.
    """
    blends, measured, unread = [], [], []
    for name in model_names(files=store.files):
        if name == store.name:
            continue
        try:
            other = ModelStore(name, files=store.files)
            in_blend = store.name in {s["model"] for s in _recipe(other)}
            is_reference = (other.read_model().get("build") or {}).get("reference") == store.name
            blends += [name] * in_blend
            measured += [name] * is_reference
        except Exception:  # any fault of any other model, for the reason above
            unread.append(name)
    return blends, measured, unread


@host_mutating
def remove(
    model: str,
    *,
    yes: bool = False,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Delete a model and everything in it. Without ``yes`` it only says what would go.

    The batch files made from its texts (see ``batches``) go too. A removal that was
    stopped halfway can be repeated. Any other file in its work folder is listed under
    ``left`` and never deleted, and so is a folder that cannot be read; when that folder is
    one of the model's own, nothing is deleted and an error says so. Hidden files, such as
    an editor's backups, are neither deleted nor listed. The blends made from the model are listed under ``used_by``: they
    stay, and cannot be used without it. The models built with it as their reference are
    listed under ``reference_of``: they can be used, and not built again without another
    reference. A model that cannot be read is listed under ``unread``, since it may be one
    of them. The default model stays the default while its removal is refused.
    """
    store = ModelStore(model, data_dir=data_dir, files=files)
    batch_files, left = store.work_keys()
    keys = [*store.keys(), *batch_files]
    own = []
    if files is None:
        root = _data_dir(data_dir)
        closed = unreadable_folders(root, store.prefix, store.work_prefix)
        left = [str(root / key) for key in left] + [f"{root / key}{os.sep}" for key in closed]
        own = [f"{root / key}{os.sep}" for key in closed
               if key.startswith(store.prefix) and "/." not in key]  # fmt: skip
    if not keys and not left:
        store.require()
    others = [path for path in left if path not in own]  # those are in the error already
    note = f"; left alone, delete by hand if unwanted: {', '.join(others)}" if others else ""
    used_by, reference_of, unread = _models_using(store)
    if used_by:
        note += f"; blends that cannot be used without it: {', '.join(used_by)}"
    if reference_of:
        note += (
            f"; models that have it as their reference: {', '.join(reference_of)} (once it is "
            "gone, build them with: penlike build <model> --reference '')"
        )
    if unread:
        note += f"; could not read, so not checked for a use of it: {', '.join(unread)}"
    blocked = own and (
        f"cannot delete {model!r} while these folders cannot be read (make them readable, or "
        f"delete them by hand): {', '.join(own)}"
    )
    if blocked and yes:
        raise PenlikeError(f"{blocked}. Nothing was deleted")
    if not yes:
        planned = f"would delete {len(keys)} files of {model!r}; repeat with --yes to do it"
        summary = f"{blocked or planned}{note}"
        return {
            "ok": True,
            "dry_run": True,
            "summary": summary,
            "files": keys,
            "left": left,
            "used_by": used_by,
            "reference_of": reference_of,
            "unread": unread,
            "text": "\n".join([summary, *([] if blocked else keys)]),
        }
    current = settings(data_dir=data_dir, files=files)
    is_default = current.get("default_model") == model
    if is_default:  # first: a default that names no model could not be taken back
        without = {k: v for k, v in current.items() if k != "default_model"}
        write_settings(without, data_dir=data_dir, files=files)
    try:
        store.delete()
    except PenlikeError:
        if is_default and model in model_names(files=store.files):
            with suppress(OSError):  # the refusal is the error to show
                write_settings(current, data_dir=data_dir, files=files)
        raise
    return {
        "ok": True,
        "summary": f"deleted {model!r} ({len(keys)} files){note}",
        "left": left,
        "used_by": used_by,
        "reference_of": reference_of,
        "unread": unread,
    }


# -- sources -------------------------------------------------------------------------


def sources() -> dict:
    """List the built-in sourcers, what each reads, and whether it can run on this machine."""
    found = _sources.requirements()
    lines = []
    for name, info in found.items():
        state = "ready" if info["ready"] else f"needs: {info['to_enable']}"
        lines.append(f"{name}: {info['reads']} [{state}]")
    lines.append(
        "custom: any function yielding dicts with a 'text', referenced as "
        "module:function or path/to/file.py:function"
    )
    return {
        "ok": True,
        "summary": f"{len(found)} built-in sourcers",
        "sources": found,
        "text": "\n".join(lines),
    }


def _call_sourcer(sourcer, refs, since, until, limit, meta, option):
    return sourcer(
        *refs,
        since=since,
        until=until,
        limit=limit,
        me=tuple(meta.get("me", [])),
        **_options(option),
    )


def _options(pairs: list[str] | None) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for pair in pairs or []:
        key, separator, value = pair.partition("=")
        if not separator:
            raise PenlikeError(f"an option is written key=value; got {pair!r}")
        try:
            out[key] = json.loads(value)
        except json.JSONDecodeError:
            out[key] = value
    return out


@host_mutating
def gather(
    model: str,
    source: str,
    refs: list[str] | None = None,
    *,
    since: str | None = None,
    until: str | None = None,
    limit: int | None = None,
    include_others: bool = False,
    min_words: int = 5,
    dry_run: bool = False,
    option: list[str] | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Read texts from a source into a model.

    ``source`` is a built-in sourcer (see ``sources``) or a reference to your own.
    ``since`` and ``until`` bound the dates kept (``until`` is exclusive). For a
    person model only the author's own texts are kept unless ``include_others``.
    Texts already in the model are skipped. ``option`` passes ``key=value``
    settings to the sourcer. ``dry_run`` counts without storing.

    The result says how many kept texts are dated in the era of language models,
    because those may not be the author's own words.
    """
    store = _store(model, data_dir=data_dir, files=files)
    meta = store.read_model()
    sourcer = _sources.resolve_sourcer(source)
    low, high = parse_date(since), parse_date(until)
    existing = store.read_docs()
    known = {doc["id"] for doc in existing}
    person = meta["kind"] == "person"
    counts: Counter[str] = Counter()
    added: list[dict[str, Any]] = []
    refs = list(refs or [])
    try:
        produced = _call_sourcer(sourcer, refs, since, until, limit, meta, option)
    except TypeError as error:
        raise PenlikeError(
            f"the sourcer {source!r} could not be called ({error}). A sourcer is "
            "def read(*refs, since=None, until=None, limit=None, me=(), **options)"
        ) from None
    # A sourcer warns about what it skipped (a dead link, a scanned PDF); every
    # surface shows the result, so the warnings go there, not only to stderr.
    with _warnings.catch_warnings(record=True) as caught:
        _warnings.simplefilter("always")
        for raw in produced:
            counts["read"] += 1
            try:
                doc = normalize_doc(raw, source=source if isinstance(source, str) else "custom")
            except PenlikeError:
                counts["not usable"] += 1
                continue
            if person and doc["is_self"] is False and not include_others:
                counts["by someone else"] += 1
            elif (low or high) and not doc["date"]:
                counts["undated"] += 1
            elif (low and doc["date"] < low) or (high and doc["date"] >= high):
                counts["outside the dates"] += 1
            elif doc["words"] < min_words:
                counts["too short"] += 1
            elif doc["id"] in known:
                counts["already in the model"] += 1
            else:
                known.add(doc["id"])
                added.append(doc)
                if limit and len(added) >= limit:
                    break
        if sourcer in _sources.SOURCERS.values() and isinstance(produced, Generator):
            produced.close()  # stopped by the limit, it still says what it left out
    in_ai_era = sum(1 for doc in added if doc["date"] and doc["date"] >= parse_date(AI_ERA_START))
    unverified = sum(1 for doc in added if doc["is_self"] is None) if person else 0
    if added and not dry_run:
        store.write_docs(existing + added)
        meta["n_docs"] = len(_live(existing + added))
        meta.setdefault("gathered", []).append(
            {
                "at": _now(),
                "source": str(source),
                "refs": list(refs),
                "since": low,
                "until": high,
                "added": len(added),
            }
        )
        meta["built"] = None
        store.write_model(meta)
    skipped = {k: v for k, v in counts.items() if k != "read"}
    warnings = [str(w.message) for w in caught if issubclass(w.category, UserWarning)]
    if in_ai_era:
        warnings.append(
            f"{in_ai_era} of the texts are dated on or after {AI_ERA_START}, when language "
            "models came into general use; some may not be the author's own words. To keep "
            f"them out: penlike screen {store.name} --tier date --run"
        )
    if unverified:
        warnings.append(
            f"{unverified} texts do not say who wrote them; they were kept on trust. Set the "
            "author's addresses with 'me' when making the model to check authorship"
        )
    verb = "would add" if dry_run else "added"
    lines = [f"{verb} {len(added)} texts to {store.name!r} (read {counts['read']})"]
    lines += [f"  skipped, {reason}: {count}" for reason, count in skipped.items()]
    lines += [f"warning: {w}" for w in warnings]
    if added and not dry_run:
        lines.append(f"next: penlike build {store.name}")
    return {
        "ok": True,
        "summary": lines[0],
        "added": len(added),
        "read": counts["read"],
        "skipped": skipped,
        "in_ai_era": in_ai_era,
        "warnings": warnings,
        "text": "\n".join(lines),
    }


def docs(
    model: str | None = None,
    *,
    register: str | None = None,
    excluded: bool = False,
    limit: int = 20,
    full: bool = False,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """List a model's texts: id, date, register and the first words. ``full`` prints whole texts."""
    store = _store(model, data_dir=data_dir, files=files)
    found = [
        doc
        for doc in store.read_docs()
        if bool(doc.get("excluded")) == excluded
        and (not register or doc.get("register") == register)
    ]
    shown = found[:limit] if limit else found
    lines = []
    for doc in shown:
        head = f"{doc['id']}  {(doc['date'] or 'undated')[:10]}  {doc.get('register') or '-'}  {doc['words']}w"
        if doc.get("excluded"):
            head += f"  [excluded: {doc['excluded']}]"
        body = doc["text"] if full else " ".join(doc["text"].split())[:100]
        lines.append(f"{head}\n{body}\n" if full else f"{head}  {body}")
    return {
        "ok": True,
        "summary": f"{len(found)} texts, showing {len(shown)}",
        "docs": shown
        if full
        else [{k: d[k] for k in ("id", "date", "register", "words", "excluded")} for d in shown],
        "text": "\n".join(lines),
    }


def exclude(
    model: str,
    ids: list[str],
    *,
    reason: str = "by hand",
    undo: bool = False,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Keep texts out of the model without deleting them, or put them back with ``undo``."""
    store = _store(model, data_dir=data_dir, files=files)
    wanted, all_docs = set(ids), store.read_docs()
    changed = 0
    for doc in all_docs:
        if doc["id"] in wanted and bool(doc.get("excluded")) == undo:
            doc["excluded"] = None if undo else reason
            changed += 1
    missing = wanted - {doc["id"] for doc in all_docs}
    if changed:
        store.write_docs(all_docs)
        meta = store.read_model()
        meta.update(n_docs=len(_live(all_docs)), built=None)
        store.write_model(meta)
    verb = "put back" if undo else "excluded"
    return {
        "ok": not missing,
        "summary": f"{verb} {changed} texts"
        + (f"; not found: {', '.join(sorted(missing))}" if missing else ""),
        "changed": changed,
    }


def screen(
    model: str,
    *,
    tier: str = "date",
    cutoff: str = AI_ERA_START,
    run: bool = False,
    sample: int = 5,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Screen a model's texts for machine-written content. States the cost first.

    Tiers: date (free), cheap (no model), heavy (local models), agent (tokens).
    Without ``run`` nothing is changed: the call reports what the tier does, what it
    costs on this corpus, and for the date tier how many texts it would exclude.
    With ``run`` the flagged texts are excluded (never deleted; ``exclude --undo``
    puts them back).
    """
    store = _store(model, data_dir=data_dir, files=files)
    all_docs = store.read_docs()
    result = _screen.screen(all_docs, tier=tier, cutoff=cutoff, run=run, sample=sample)
    plan, flagged = result["plan"], set(result["flagged"])
    lines = [
        f"tier {tier}: {plan['does']}",
        f"cost: {plan['costs']}",
        f"needs: {plan['needs']}",
        f"corpus: {plan['documents']} texts, {plan['words']} words",
    ]
    if "estimated_seconds" in plan:
        lines.append(
            f"timed {plan['sample']['documents']} texts in {plan['sample']['seconds']}s; "
            f"the full run should take about {plan['estimated_seconds']}s"
        )
    applied = 0
    if result["ran"] and run:
        for doc in all_docs:
            if doc["id"] in flagged:
                doc["excluded"] = f"screen:{tier}"
                doc.setdefault("flags", {})["screen"] = result["findings"][doc["id"]]
                applied += 1
        if applied:
            store.write_docs(all_docs)
            meta = store.read_model()
            meta.update(n_docs=len(_live(all_docs)), built=None)
            store.write_model(meta)
        lines.append(f"excluded {applied} texts; rebuild with: penlike build {store.name}")
    elif result["ran"]:
        lines.append(f"would exclude {len(flagged)} texts; repeat with --run to do it")
    else:
        lines.append("nothing was run; repeat with --run to screen the whole corpus")
    if result.get("undated"):
        lines.append(f"{len(result['undated'])} texts have no date and were left in")
    early = sorted(
        i for i, found in result["findings"].items() if found.get("note") and i in flagged
    )
    if early:
        lines.append(
            f"{len(early)} flagged text(s) are dated before the AI era, so likely false "
            f"positives: {', '.join(early)}"
        )
    if tier in ("cheap", "heavy"):
        lines.append(
            "a detector accuses some human writing and misses some machine writing; "
            "read what it flags before trusting it (penlike docs --excluded)"
        )
    return {
        "ok": True,
        "summary": lines[-1]
        if not result["ran"]
        else f"{tier}: {len(flagged)} flagged, {applied} excluded",
        "plan": plan,
        "flagged": sorted(flagged),
        "excluded": applied,
        "text": "\n".join(lines),
    }


# -- building ------------------------------------------------------------------------


def _register_lines(records: Mapping[str, Mapping[str, Any]]) -> str:
    if not records:
        return "registers: none yet"
    lines = ["registers:"]
    for rid, record in sorted(records.items(), key=lambda item: -item[1].get("n_docs", 0)):
        name = f" ({record['name']})" if record.get("name") and record["name"] != rid else ""
        parent = f", within {record['parent']}" if record.get("parent") else ""
        rough = ", provisional" if record.get("provisional") else ""
        lines.append(
            f"  {rid}{name}: {record.get('n_docs', 0)} texts, {record.get('n_words', 0)} words{parent}{rough}"
        )
        if record.get("description"):
            lines.append(f"      {record['description']}")
    return "\n".join(lines)


def _nameable(rule: str | Callable) -> str | None:
    """What to write down so that a later build finds a filing rule again, if anything does.

    >>> _nameable("rules:by_year"), _nameable(json.loads), _nameable(lambda doc: "all")
    ('rules:by_year', 'json:loads', None)
    """
    if isinstance(rule, str):
        location, separator, attribute = rule.rpartition(":")
        if location == "__main__":  # a script or a notebook: another process has another one
            return None
        if location.endswith(".py"):  # a later build may start from another folder
            return str(Path(location).expanduser().resolve()) + separator + attribute
        return rule
    name = f"{getattr(rule, '__module__', '')}:{getattr(rule, '__qualname__', '')}"
    if name.startswith("__main__:"):
        return None
    try:
        return name if _sources.resolve_sourcer(name) is rule else None
    except (PenlikeError, ValueError):
        return None


def _build_settings(
    store: ModelStore,
    *,
    reference: str | None = None,
    situate: str | Callable | None = None,
    lam: float | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict[str, Any]:
    """The settings of a build: those given, else those of the last build, else the defaults.

    An empty ``reference`` or ``situate`` goes back to the default. Files every text that no
    one placed by hand (``filed``), and raises when the rule or the reference model cannot
    be used, so that a verb can ask before it changes anything.
    """
    live = _live(store.read_docs())
    if not live:
        raise PenlikeError(
            f"{store.name!r} has no texts; add some with: penlike gather {store.name} <source> <references>"
        )
    last = store.read_model().get("build") or {}
    kept = {"situate": situate is None, "reference": reference is None}
    given = {"situate": situate, "reference": reference, "lam": lam}
    reference = last.get("reference") if reference is None else reference
    situate = last.get("situate") if situate is None else situate
    if lam is None:
        lam = last.get("lam", _registers.DEFAULT_LAM)

    def file_texts() -> dict[str, str]:
        rule = _sources.resolve_sourcer(situate) if situate else _registers.situate
        return {doc["id"]: check_name(rule(dict(doc))) for doc in live if not doc.get("pinned")}

    def reference_profile() -> dict[str, Any] | None:
        if not reference:
            return None
        other = _store(reference, data_dir=data_dir, files=files)
        built = other.read_profile(_NORM) or {}
        if not built.get("profile"):
            raise PenlikeError(
                f"the reference model {reference!r} is not built; run: penlike build {reference}"
            )
        if not norm_is_current(built.get("norm")):
            raise PenlikeError(
                f"the reference model {reference!r} was built by another version of penlike, "
                f"which measured differently; run: penlike build {reference}"
            )
        return built["profile"]

    found, gone = {}, {}
    for setting, value, find in (
        ("situate", situate, file_texts),
        ("reference", reference, reference_profile),
    ):
        try:
            found[setting] = find()
        except Exception as error:  # the rule is the user's own code: it may raise anything
            kind = "" if isinstance(error, PenlikeError) else f"{type(error).__name__}: "
            said = f"{kind}{error}"
            if kept[setting] and value:
                gone[setting] = f"the {setting} {value!r} cannot be used now: {said}"
            elif isinstance(error, PenlikeError) or setting == "reference":
                raise
            else:
                rule = f"the filing rule {value!r}" if value else "the default filing rule"
                raise PenlikeError(f"{rule} failed: {said}") from error
    if gone:
        flags = " ".join(  # what was given goes into the command again; a function cannot
            f"--{setting} {shlex.quote('' if setting in gone else str(value))}"
            for setting, value in given.items()
            if setting in gone or not (value is None or callable(value))
        )
        again = ". The rule given was a function: give it again" if callable(situate) else ""
        raise PenlikeError(
            f"{store.name!r} was last built with other settings, and {'; '.join(gone.values())}. "
            f"To go back to the default: penlike build {store.name} {flags}{again}"
        )
    return {
        "filed": found["situate"],
        "reference_profile": found["reference"],
        "lam": lam,
        "record": {
            "reference": reference or None,
            "situate": _nameable(situate) if situate else None,
            "lam": lam,
        },
        "unnamed": bool(situate) and not _nameable(situate),
    }


def build(
    model: str | None = None,
    *,
    reference: str | None = None,
    situate: str | None = None,
    lam: float | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """File every text under a register and measure each register's profile.

    Texts are filed by situation (``situate``, a ``module:function`` reference,
    replaces the rule). Texts that a person assigned by hand stay where they were
    put. Where a register has named finer registers, each new text joins the
    nearest one if it is within ``lam`` of it, and otherwise waits in the parent.

    ``reference`` names another model to contrast with (a population, a sector).
    Without it each register is contrasted with the author's other registers.

    The model remembers ``situate``, ``reference`` and ``lam``: a later build, and the
    build that naming or merging a register sets off, uses them again. An empty
    ``situate`` or ``reference`` goes back to the default.
    """
    store = _store(model, data_dir=data_dir, files=files)
    chosen = _build_settings(
        store, reference=reference, situate=situate, lam=lam, data_dir=data_dir, files=files
    )
    lam = chosen["lam"]
    reference, reference_profile = chosen["record"]["reference"], chosen["reference_profile"]
    merged = store.read_model().get("merged") or {}
    all_docs = store.read_docs()
    live = _live(all_docs)
    records = store.read_registers()
    redirected = set()
    for doc in live:
        if not doc.get("pinned"):
            filed = chosen["filed"][doc["id"]]
            doc["register"] = merged.get(filed, filed)
            if filed in merged:
                redirected.add(filed)
    measured = {doc["id"]: _measure(doc["text"]) for doc in live}
    norm = build_norm(measured.values())
    vectors = {doc_id: style_vector(m, norm["style"]) for doc_id, m in measured.items()}

    children: dict[str, list[str]] = {}
    for rid, record in records.items():
        if record.get("parent"):
            children.setdefault(record["parent"], []).append(rid)
    for parent, kids in children.items():
        centroids = {}
        for kid in kids:
            members = [vectors[d["id"]] for d in live if d.get("pinned") and d["register"] == kid]
            if members:
                centroids[kid] = [sum(c) / len(c) for c in zip(*members)]
        waiting = [d for d in live if not d.get("pinned") and d["register"] == parent and centroids]
        if not waiting:
            continue
        # A text leaves the parent only when it is nearer a named register than it is
        # to the texts waiting with it; being close to a name is not enough.
        home = [sum(c) / len(c) for c in zip(*(vectors[d["id"]] for d in waiting))]
        for doc in waiting:
            kid, distance = _registers.nearest(vectors[doc["id"]], centroids)
            stays = _registers.vector_distance(vectors[doc["id"]], home)
            if kid and distance <= lam and distance < stays:
                doc["register"] = kid

    by_register: dict[str, list[dict[str, Any]]] = {}
    for doc in live:
        by_register.setdefault(doc["register"], []).append(doc)

    store.clear_profiles()
    for rid, members in by_register.items():
        inside = [measured[d["id"]] for d in members]
        member_ids = {d["id"] for d in members}
        outside = [m for doc_id, m in measured.items() if doc_id not in member_ids]
        profile = build_profile(inside, register=rid, norm=norm, others=outside)
        against = reference_profile or (build_profile(outside) if outside else None)
        profile["reference"] = reference or ("the author's other registers" if outside else None)
        profile["differences"] = contrast(profile, against) if against else None
        dates = sorted(d["date"] for d in members if d.get("date"))
        profile["dates"] = [dates[0][:10], dates[-1][:10]] if dates else None
        store.write_profile(rid, profile)
        record = records.setdefault(
            rid, {"name": rid, "description": "", "parent": None, "created": _now()}
        )
        record.update(
            n_docs=profile["n_docs"], n_words=profile["n_words"],
            provisional=profile["provisional"], dates=profile["dates"],
        )  # fmt: skip
    for rid, record in records.items():
        if rid not in by_register:
            record.update(n_docs=0, n_words=0)
    store.write_profile(
        _NORM, {"norm": norm, "profile": build_profile(measured.values(), register=_NORM)}
    )
    store.write_registers(records)
    store.write_docs(all_docs)
    meta = store.read_model()
    meta.update(n_docs=len(live), built=_now(), build=chosen["record"])
    store.write_model(meta)
    text = f"built {store.name!r} from {len(live)} texts\n"
    if chosen["unnamed"]:
        text += "the filing rule cannot be found again by name, so later builds will not use it\n"
    elif chosen["record"]["situate"]:
        text += f"filed by {chosen['record']['situate']}\n"
    for rid in sorted(redirected):
        text += f"{rid} was merged into {merged[rid]}, so its texts are filed there\n"
    text += _register_lines(records)
    rough = [rid for rid, r in records.items() if r.get("provisional") and r.get("n_docs")]
    if rough:
        text += (
            "\nprovisional registers rest on little text; their figures are rough: "
            + ", ".join(rough)
        )
    return {
        "ok": True,
        "summary": f"built {store.name!r}: {len(live)} texts in {len(by_register)} registers",
        "registers": records,
        "text": text,
    }


def _built(store: ModelStore) -> tuple[dict[str, Any], dict[str, Any]]:
    records, norm = store.read_registers(), store.read_profile(_NORM)
    if not norm or not store.read_model().get("built"):
        raise PenlikeError(
            f"{store.name!r} changed since it was last built, or never was; run: penlike build {store.name}"
        )
    if not norm_is_current(norm["norm"]):
        raise PenlikeError(
            f"{store.name!r} was built by another version of penlike, which measured "
            f"differently; run: penlike build {store.name}"
        )
    return records, norm["norm"]


def registers(
    model: str | None = None,
    *,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """List a model's registers: how much text each rests on, and what it was named."""
    store = _store(model, data_dir=data_dir, files=files)
    records = store.read_registers()
    return {
        "ok": True,
        "summary": f"{len(records)} registers",
        "registers": records,
        "text": _register_lines(records),
    }


def propose(
    model: str | None = None,
    *,
    lam: float = _registers.DEFAULT_LAM,
    min_size: int = 5,
    min_separation: float = _registers.DEFAULT_MIN_SEPARATION,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Look for registers nobody named yet: groups of texts that are written differently.

    Returns proposals, each with the texts in it, what sets it apart and whom the
    texts were for. Read a few of its ``typical_docs``, then name it with
    ``register-add --proposal``. Lower ``lam`` to find finer groups, and
    ``min_separation`` to see groups that stand less clearly apart.
    """
    store = _store(model, data_dir=data_dir, files=files)
    _, norm = _built(store)
    live = _live(store.read_docs())
    vectors = {doc["id"]: style_vector(_measure(doc["text"]), norm["style"]) for doc in live}
    found = _registers.propose(
        live, vectors, lam=lam, min_size=min_size, min_separation=min_separation
    )
    lines = []
    for p in found:
        lines.append(
            f"{p['proposal']}: {p['n_docs']} texts within {p['parent']} (separation {p['separation']})"
        )
        if p["differs_by"]:
            lines.append("    differs by " + "; ".join(p["differs_by"]))
        if p["mostly_to"]:
            lines.append("    mostly to " + ", ".join(p["mostly_to"]))
        lines.append("    read: penlike docs --full  (ids " + ", ".join(p["typical_docs"]) + ")")
    text = (
        "\n".join(lines)
        if lines
        else (
            "No register splits into separate groups at these settings. Lower --lam for finer groups."
        )
    )
    return {"ok": True, "summary": f"{len(found)} proposal(s)", "proposals": found, "text": text}


def register_add(
    model: str,
    name: str,
    *,
    parent: str | None = None,
    description: str = "",
    proposal: str | None = None,
    ids: list[str] | None = None,
    lam: float = _registers.DEFAULT_LAM,
    min_size: int = 5,
    min_separation: float = _registers.DEFAULT_MIN_SEPARATION,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Name a register and put texts in it, from a proposal or from a list of text ids.

    The texts are pinned there, and they are what later texts are compared with.
    Use the same ``lam``, ``min_size`` and ``min_separation`` as the ``propose`` call
    the proposal came from.
    """
    store = _store(model, data_dir=data_dir, files=files)
    check_name(name)
    records = store.read_registers()
    if name in records or name in (GENERAL, _NORM):
        raise PenlikeError(f"a register named {name!r} already exists or is reserved")
    _build_settings(store, data_dir=data_dir, files=files)  # raises before anything changes
    ids = set(ids or [])
    if proposal:
        found = propose(
            store.name, lam=lam, min_size=min_size, min_separation=min_separation,
            data_dir=data_dir, files=files,
        )  # fmt: skip
        match = [p for p in found["proposals"] if p["proposal"] == proposal]
        if not match:
            raise PenlikeError(
                f"no proposal {proposal!r} at these settings; run: penlike propose {store.name}"
            )
        ids |= set(match[0]["docs"])
        parent = parent or match[0]["parent"]
    if not ids:
        raise PenlikeError("give the texts of the register: --proposal <id> or --ids <id> <id> ...")
    if parent and parent not in records:
        raise PenlikeError(f"no register named {parent!r} to put it within")
    all_docs = store.read_docs()
    unknown = ids - {doc["id"] for doc in _live(all_docs)}
    if unknown:
        raise PenlikeError(
            f"no such texts in {store.name!r}: {', '.join(sorted(unknown))}; "
            f"list them with: penlike docs {store.name}"
        )
    moved = 0
    for doc in all_docs:
        if doc["id"] in ids:
            doc.update(register=name, pinned=True)
            moved += 1
    records[name] = {"name": name, "description": description, "parent": parent, "created": _now()}
    store.write_registers(records)
    store.write_docs(all_docs)
    meta = store.read_model()
    if (meta.get("merged") or {}).pop(name, None):  # the name is a register again
        store.write_model(meta)
    rebuilt = build(store.name, data_dir=data_dir, files=files)
    return {
        "ok": True,
        "summary": f"added the register {name!r}, naming {moved} texts as its own",
        "registers": rebuilt["registers"],
        "text": rebuilt["text"],
    }


def register_edit(
    model: str,
    register: str,
    *,
    name: str | None = None,
    description: str | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Give a register a display name or a description. Its identifier never changes."""
    store = _store(model, data_dir=data_dir, files=files)
    records = store.read_registers()
    if register not in records:
        raise PenlikeError(f"no register {register!r}; there are: {', '.join(sorted(records))}")
    if name is not None:
        records[register]["name"] = name
    if description is not None:
        records[register]["description"] = description
    store.write_registers(records)
    return {"ok": True, "summary": f"updated {register!r}", "register": records[register]}


def register_merge(
    model: str,
    register: str,
    into: str,
    *,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Merge one register into another, when the two turn out to be written the same way.

    Later builds file the texts of the merged register under the other one too, until
    ``register-add`` makes a register of that name again.
    """
    store = _store(model, data_dir=data_dir, files=files)
    if register == into:
        raise PenlikeError(f"{register!r} cannot be merged into itself")
    records = store.read_registers()
    for rid in (register, into):
        if rid not in records:
            raise PenlikeError(f"no register {rid!r}; there are: {', '.join(sorted(records))}")
    _build_settings(store, data_dir=data_dir, files=files)  # raises before anything changes
    all_docs = store.read_docs()
    moved = 0
    for doc in all_docs:
        if doc.get("register") == register:
            doc.update(register=into, pinned=True)
            moved += 1

    def above_of(rid: str) -> list[str]:
        """The registers *rid* is within, the nearest first, up to one met before."""
        above, parent = [], records[rid].get("parent")
        while parent in records:
            above.append(parent)
            if parent == rid or above.count(parent) > 1:
                break
            parent = records[parent].get("parent")
        return above

    if register in above_of(into):  # merged into a part of itself: the part takes its place
        records[into]["parent"] = records[register].get("parent")
    del records[register]
    for record in records.values():
        if record.get("parent") == register:
            record["parent"] = into
    if into in above_of(into):  # an earlier version could leave a register within itself
        records[into]["parent"] = None
    meta = store.read_model()
    merged = {
        old: into if new == register else new for old, new in (meta.get("merged") or {}).items()
    }
    merged.pop(into, None)
    meta["merged"] = {**merged, register: into}
    store.write_model(meta)
    notes_text = store.read_notes(register)
    if notes_text:
        store.write_notes(into, (store.read_notes(into) + "\n" + notes_text).strip() + "\n")
        store.write_notes(register, "")
    store.write_registers(records)
    store.write_docs(all_docs)
    rebuilt = build(store.name, data_dir=data_dir, files=files)
    return {
        "ok": True,
        "summary": f"merged {register!r} into {into!r} ({moved} texts)",
        "text": rebuilt["text"],
    }


def assign(
    model: str,
    register: str,
    ids: list[str],
    *,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """File texts under a register by hand. The choice is kept through every later build."""
    store = _store(model, data_dir=data_dir, files=files)
    records = store.read_registers()
    if register not in records:
        raise PenlikeError(f"no register {register!r}; there are: {', '.join(sorted(records))}")
    all_docs, wanted, moved = store.read_docs(), set(ids), 0
    for doc in all_docs:
        if doc["id"] in wanted:
            doc.update(register=register, pinned=True)
            moved += 1
    store.write_docs(all_docs)
    meta = store.read_model()
    meta["built"] = None
    store.write_model(meta)
    return {
        "ok": moved == len(wanted),
        "summary": f"filed {moved} texts under {register!r}; rebuild to update the profiles",
    }


# -- notes ---------------------------------------------------------------------------

_NOTE_SECTIONS = {
    "observation": "## Observations",
    "hypothesis": "## Hypotheses (not yet supported; never act on these alone)",
}


def note(
    model: str,
    text: str,
    *,
    register: str = GENERAL,
    source: str | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Record something about how the author writes that numbers do not capture.

    For example how they open a request, what they explain and what they assume,
    how they disagree. ``source`` says what the note rests on (text ids, such as
    ``doc:3f2a...``); a note without one is filed as a hypothesis. ``register`` is
    ``general`` for what holds everywhere, and the only one on a blend, where a note
    says how a conflict between the sources was settled.
    """
    store = _store(model, data_dir=data_dir, files=files, blends=True)
    if register != GENERAL and register not in store.read_registers():
        raise PenlikeError(
            f"no register {register!r}; use one of the model's registers or {GENERAL!r}"
        )
    line = " ".join(text.split())
    if not line:
        raise PenlikeError("the note is empty")
    kind = "observation" if source else "hypothesis"
    entry = f"- {line} [source: {source}]" if source else f"- {line}"
    current = store.read_notes(register) or f"# Notes on {store.name}, register {register}\n"
    heading = _NOTE_SECTIONS[kind]
    if heading in current:
        head, _, tail = current.partition(heading)
        section, separator, rest = tail.partition("\n## ")
        current = (
            head
            + heading
            + section.rstrip("\n")
            + "\n"
            + entry
            + "\n"
            + (("\n## " + rest) if separator else "")
        )
    else:
        current = current.rstrip("\n") + f"\n\n{heading}\n\n{entry}\n"
    store.write_notes(register, current)
    return {"ok": True, "summary": f"recorded one {kind} on {register!r}", "kind": kind}


def notes(
    model: str | None = None,
    *,
    register: str | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Read the notes on a model: one register's, or all of them."""
    store = _store(model, data_dir=data_dir, files=files, blends=True)
    wanted = [register] if register else store.note_registers()
    found = {rid: store.read_notes(rid) for rid in wanted if store.read_notes(rid).strip()}
    text = "\n\n".join(found.values()) if found else "No notes yet. Record one with: penlike note"
    return {
        "ok": True,
        "summary": f"notes on {len(found)} register(s)",
        "notes": found,
        "text": text,
    }


# -- the guide ------------------------------------------------------------------------

_GUIDE_HEADER = (
    "# Author-choice guide\n\n"
    "Which model to write with, in which situation. Read it before choosing a model; "
    "keep it with `penlike guide-add`, or edit the file by hand.\n"
)
_GUIDE_LOG = "## Log"


def guide(*, data_dir: str | None = None, files: MutableMapping | None = None) -> dict:
    """The author-choice guide: which model to write with, in which situation.

    Models say how an author writes; the guide says when to write like whom (the
    subject, the audience, the part of the text) and what not to overdo. It is kept
    by the person or by an agent on their behalf, with ``guide-add`` for a dated line
    or by editing the file. Read it whenever a request leaves the choice of author
    open.
    """
    text = _read_guide(data_dir=data_dir, files=files)
    where = str(_data_dir(data_dir) / "config" / "guide.md") if files is None else "config/guide.md"
    if not text.strip():
        return {
            "ok": True,
            "summary": "no guide yet",
            "path": where,
            "guide": "",
            "text": f'No author-choice guide yet. Start one with: penlike guide-add "..." (file: {where})',
        }
    return {
        "ok": True,
        "summary": f"{len(text.splitlines())} lines",
        "path": where,
        "guide": text,
        "text": text,
    }


def guide_add(
    text: str,
    *,
    source: str | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Append one dated line to the author-choice guide's log.

    The line records a preference or a lesson about which model to use when, for
    example "DFW only for a few sarcastic passages, never a whole section".
    ``source`` says where it came from (a request, an essay, a review); a line with
    none is the agent's own inference and is marked so. Larger edits go in the file
    itself (``penlike guide`` prints its path).
    """
    line = " ".join(text.split())
    if not line:
        raise PenlikeError("the guide line is empty")
    stamp = _now()[:10]
    tag = f" [source: {source}]" if source else " [inferred]"
    entry = f"- {stamp}: {line}{tag}"
    current = _read_guide(data_dir=data_dir, files=files) or _GUIDE_HEADER
    if _GUIDE_LOG in current:
        current = current.rstrip("\n") + "\n" + entry + "\n"
    else:
        current = current.rstrip("\n") + f"\n\n{_GUIDE_LOG}\n\n{entry}\n"
    _write_guide(current, data_dir=data_dir, files=files)
    return {"ok": True, "summary": "added one line to the guide", "entry": entry}


# -- writing -------------------------------------------------------------------------


def route(
    *,
    like: str | None = None,
    style: str | None = None,
    channel: str | None = None,
    to: list[str] | None = None,
    audience: str | None = None,
    reply: bool = False,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Choose the register for a piece of writing, and say why it was chosen.

    Name a ``style``, or describe the situation: the ``channel`` (email, github,
    ...), whom it is ``to``, the ``audience`` size (one, few, many, public), and
    whether it is a ``reply``. With nothing given, the register with the most text
    is returned and marked as a fallback.

    In a blend every source is routed on its own. A ``style`` applies to the sources
    that have it, and ``model:register+model:register`` names one for each.
    """
    store = _store(like, data_dir=data_dir, files=files, blends=True)
    situation = {
        "channel": channel,
        "to": to or (),
        "audience": audience,
        "reply": reply if (reply or channel == "github") else None,
    }
    if _recipe(store):
        return _route_blend(store, style, situation, data_dir=data_dir, files=files)
    records, _ = _built(store)
    chosen = _registers.route(records, store.read_docs(), style=style, **situation)
    text = f"{chosen['register']} ({chosen['how']}): {chosen['reason']}"
    if chosen["alternatives"]:
        text += "\nother registers: " + ", ".join(chosen["alternatives"])
    return {"ok": True, "summary": text.split("\n")[0], "model": store.name, **chosen, "text": text}


#: The ways a register is chosen, the surest first. A blend is as sure as its least sure source.
_HOW = ("named", "readers", "situation", "channel", "fallback")


def _route_blend(
    store: ModelStore, style: str | None, situation: Mapping[str, Any], *, data_dir: Any, files: Any
) -> dict:
    recipe = _recipe(store)
    named = read_style(style, [s["model"] for s in recipe])
    unused = list(named or ())
    taken = False
    parts = []
    for source, share in zip(recipe, shares(recipe)):
        name = source["model"]
        try:
            origin = _source_store(source, data_dir=data_dir, files=files)
            records, _ = _built(origin)
            wanted = source["register"]
            if named:
                # Each source takes one pair; whatever is left at the end is an error.
                own = [(m, r) for m, r in unused if m == name and (not wanted or r == wanted)]
                if own:
                    unused.remove(own[0])
                    wanted = own[0][1]
            elif style and not wanted and _registers.has_style(records, style):
                wanted, taken = style, True
            chosen = _registers.route(records, origin.read_docs(), style=wanted, **situation)
            if source["register"] and chosen["register"] != source["register"]:
                # A style may match part of a name; a recipe means one register exactly.
                raise PenlikeError(
                    f"its register {source['register']!r} is gone (there are: "
                    f"{', '.join(sorted(records))}); write the recipe again with: penlike blend"
                )
        except PenlikeError as error:
            raise PenlikeError(f"the blend {store.name!r} cannot use {name!r}: {error}") from None
        parts.append(
            {
                "model": name,
                "weight": share,
                "description": records[chosen["register"]].get("description") or "",
                **chosen,
            }
        )
    if unused or (style and not named and not taken):
        raise PenlikeError(
            f"the style {style!r} names no register that the blend {store.name!r} "
            f"({describe_recipe(recipe)}) is free to use"
        )
    register = write_style([(p["model"], p["register"]) for p in parts])
    how = max((p["how"] for p in parts), key=_HOW.index)
    lines = [
        f"{show_share(p['weight'])} {p['model']}:{p['register']} ({p['how']}): {p['reason']}"
        for p in parts
    ]
    return {
        "ok": True,
        "summary": f"{register} ({how})",
        "model": store.name,
        "register": register,
        "name": register,
        "how": how,
        "reason": "; ".join(lines),
        "alternatives": [f"{p['model']}:{r}" for p in parts for r in p["alternatives"]],
        "sources": parts,
        "text": "\n".join([f"the blend {store.name}, least sure source: {how}", *lines]),
    }


def _example(doc: Mapping[str, Any], *, author: str = "") -> str:
    return (
        f'<example id="{doc["id"]}" date="{doc["date"] or "undated"}"'
        + (f' author="{author}"' if author else "")
        + (f' excerpt="true" of_words="{doc["of_words"]}"' if doc.get("excerpt") else "")
        + f">\n{doc['text']}\n</example>"
    )


def exemplars(
    *,
    like: str | None = None,
    style: str | None = None,
    channel: str | None = None,
    to: list[str] | None = None,
    audience: str | None = None,
    reply: bool = False,
    n: int = 5,
    words: int | None = None,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Pick texts by the author to show as examples, for the register the request routes to.

    Texts to the same readers come first, then a spread over readers and dates.
    ``words`` prefers examples near the length of what is to be written. A register
    of long texts gives up to three excerpts of about ``words`` words instead:
    whole paragraphs from the middle of a text, labelled with the text's id. A blend
    shares ``n`` out by weight, and every example names the source it is by and has the
    signature at its end removed.
    """
    chosen = route(
        like=like,
        style=style,
        channel=channel,
        to=to,
        audience=audience,
        reply=reply,
        data_dir=data_dir,
        files=files,
    )
    if "sources" in chosen:
        return _blend_exemplars(
            chosen, n=n, situation={"to": to, "words": words}, data_dir=data_dir, files=files
        )
    store = _store(chosen["model"], data_dir=data_dir, files=files)
    members = [d for d in store.read_docs() if d.get("register") == chosen["register"]]
    picked = _registers.select_exemplars(members, n=n, to=to or (), words=words)
    shown = [
        {
            "id": d["id"],
            "date": (d["date"] or "")[:10],
            "words": d["words"],
            "text": d["text"],
            **({"excerpt": True, "of_words": d["of_words"]} if d.get("excerpt") else {}),
        }
        for d in picked
    ]
    return {
        "ok": bool(shown),
        "summary": f"{len(shown)} {'excerpts' if any(d.get('excerpt') for d in shown) else 'examples'} from {chosen['register']}",
        "register": chosen["register"],
        "exemplars": shown,
        "text": "\n\n".join(_example(d) for d in shown),
    }


def _blend_exemplars(
    chosen: Mapping[str, Any], *, n: int, situation: Mapping[str, Any], data_dir: Any, files: Any
) -> dict:
    parts = chosen["sources"]
    shown = []
    for part, count in zip(parts, split_count(n, [p["weight"] for p in parts])):
        found = exemplars(
            like=part["model"], style=part["register"], n=count, **situation,
            data_dir=data_dir, files=files,
        )  # fmt: skip
        author = f"{part['model']}:{part['register']}"
        shown += [{**d, "text": unsigned(d["text"]), "author": author} for d in found["exemplars"]]
    return {
        "ok": bool(shown),
        "summary": f"{len(shown)} examples from {chosen['register']}",
        "register": chosen["register"],
        "exemplars": shown,
        "text": "\n\n".join(_example(d, author=d["author"]) for d in shown),
    }


def _blend_profile(
    chosen: Mapping[str, Any], *, data_dir: Any, files: Any
) -> tuple[dict[str, Any], list[tuple[str, ModelStore, dict[str, Any]]]]:
    """The blended profile of a routed blend, and each source's name, store and own profile."""
    parts = []
    for part in chosen["sources"]:
        store = _store(part["model"], data_dir=data_dir, files=files)
        profile = store.read_profile(part["register"]) or {}
        parts.append((f"{part['model']}:{part['register']}", store, profile))
    weights = [part["weight"] for part in chosen["sources"]]
    blended = blend_profiles([(name, w, p) for (name, _, p), w in zip(parts, weights)])
    return blended, parts


def _example_lines(found: Mapping[str, Any]) -> list[str]:
    lines = [
        "Take the style from these, never the content. They are private: do not quote them in what you write."
    ]
    if any(d.get("excerpt") for d in found["exemplars"]):
        lines.append(
            "Texts in this register are long: these are excerpts (whole paragraphs from the middle of a text), not whole texts."
        )
    return [*lines, found["text"] or "(no example of usable length in this register)"]


def _check_lines(model: str, register: str) -> list[str]:
    return [
        "## After drafting",
        f"Check the draft against this register: penlike check <draft> --like {model} --style {register}",
        "Change what it reports, and check once more. Stop after two rounds.",
    ]


def brief(
    *,
    like: str | None = None,
    style: str | None = None,
    channel: str | None = None,
    to: list[str] | None = None,
    audience: str | None = None,
    reply: bool = False,
    n: int = 5,
    words: int | None = None,
    figures_only: bool = False,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Everything needed to write in an author's style, for one piece of writing.

    Routes the request to a register, then returns that register's measured
    profile, the notes on it, and examples by the author. Read it before
    drafting; check the draft against the same register afterwards.

    For a blend the figures are averaged by weight, and the notes and examples are
    given source by source, each under its name. ``warnings`` lists where the sources
    are too far apart for the average to describe anybody.

    ``figures_only`` leaves out every word that comes from the texts or from the people
    who keep the model: examples, notes, descriptions, greetings, signatures, word
    sequences, and the names of models and registers. Any of them can name somebody the
    author writes to. Use it when the reader of the brief is not the author.
    """
    if figures_only:
        return _figures_brief(
            like=like,
            style=style,
            channel=channel,
            to=to,
            audience=audience,
            reply=reply,
            data_dir=data_dir,
            files=files,
        )
    chosen = route(
        like=like,
        style=style,
        channel=channel,
        to=to,
        audience=audience,
        reply=reply,
        data_dir=data_dir,
        files=files,
    )
    if "sources" in chosen:
        return _blend_brief(
            chosen, n=n, situation={"to": to, "words": words}, data_dir=data_dir, files=files
        )
    store = _store(chosen["model"], data_dir=data_dir, files=files)
    meta = store.read_model()
    rid = chosen["register"]
    record = store.read_registers()[rid]
    profile = store.read_profile(rid) or {}
    found = exemplars(
        like=store.name, style=rid, to=to, n=n, words=words, data_dir=data_dir, files=files
    )
    subject = {"person": "the author", "group": "this group", "corpus": "this corpus"}[meta["kind"]]
    parts = [
        f"# Writing like {store.name} ({meta['kind']}): register {record.get('name') or rid}",
        f"Register chosen: {rid}, by {chosen['how']}. {chosen['reason']}.",
    ]
    if record.get("description"):
        parts.append(record["description"])
    if chosen["how"] in ("fallback", "channel"):
        parts.append(
            "This register is a guess. If the writing is for another situation, ask which of "
            "these fits: " + ", ".join([rid, *chosen["alternatives"]])
        )
    parts += [
        "",
        f"## How {subject} writes here, measured",
        render_profile(profile, differences=profile.get("differences")),
    ]
    for scope in (GENERAL, rid):
        text = store.read_notes(scope).strip()
        if text:
            parts += ["", f"## Notes ({scope})", text]
    parts += [
        "",
        f"## Examples by {subject}",
        *_example_lines(found),
        "",
        *_check_lines(store.name, rid),
        "",
        _RESPONSIBLE_USE
        if meta.get("basis") != "self" or meta["kind"] != "person"
        else "This is a model of its own author. What is written with it is theirs to approve before it is sent.",
    ]
    return {
        "ok": True,
        "summary": f"brief for {store.name}, register {rid} ({chosen['how']})",
        "model": store.name,
        "register": rid,
        "how": chosen["how"],
        "provisional": bool(profile.get("provisional")),
        "text": "\n".join(parts),
    }


#: What a figures-only brief may take from a profile: numbers, and words from penlike's own
#: closed lists (feature labels, function words). A new profile key stays out until named here.
_FIGURES = ("n_docs", "n_words", "provisional", "scalars", "presence", "differences")


def _figures_brief(*, data_dir: Any, files: Any, **request: Any) -> dict:
    """The measured figures alone: no text of the author's, no note, no name."""
    try:
        chosen = route(data_dir=data_dir, files=files, **request)
        if "sources" in chosen:
            profile, _ = _blend_profile(chosen, data_dir=data_dir, files=files)
        else:
            store = _store(chosen["model"], data_dir=data_dir, files=files)
            profile = store.read_profile(chosen["register"]) or {}
        profile = {key: profile[key] for key in _FIGURES if key in profile}
        figures = render_profile(profile, differences=profile.get("differences"))
        provisional = bool(profile.get("provisional"))
    except Exception:  # any message or traceback names models, registers, paths or values
        raise PenlikeError(
            "no figures to give for this request. The author can see why with the same "
            "command without --figures-only"
        ) from None
    guess = chosen["how"] in ("fallback", "channel")
    parts = [
        "# How this author writes, in figures",
        "No example, note, greeting or name is given here: they are private to the author.",
        *(["The kind of writing was guessed, so hold to these loosely."] if guess else []),
        "",
        figures,
        "",
        _RESPONSIBLE_USE,
    ]
    return {
        "ok": True,
        "summary": "figures only",
        "provisional": provisional,
        "text": "\n".join(parts),
    }


def _blend_brief(
    chosen: Mapping[str, Any], *, n: int, situation: Mapping[str, Any], data_dir: Any, files: Any
) -> dict:
    store = _store(chosen["model"], data_dir=data_dir, files=files, blends=True)
    profile, parts = _blend_profile(chosen, data_dir=data_dir, files=files)
    found = _blend_exemplars(chosen, n=n, situation=situation, data_dir=data_dir, files=files)
    conflicts, uncounted = conflict_lines(profile), uncounted_lines(profile)
    routed = chosen["sources"]
    lines = [
        f"# Writing in the blend {store.name}: {describe_recipe(_recipe(store))}",
        "A blend of the styles below. None of their authors writes exactly this way.",
        *(
            f"- {show_share(p['weight'])} {p['model']}, register {p['register']}, by {p['how']}: "
            f"{p['reason']}." + (f"\n  {p['description']}" if p["description"] else "")
            for p in routed
        ),
    ]
    if store.read_model().get("description"):
        lines.append(store.read_model()["description"])
    if guessed := [p for p in routed if p["how"] in ("fallback", "channel")]:
        lines.append(
            "A register is a guess for: "
            + "; ".join(
                f"{p['model']} (others: {', '.join(p['alternatives']) or 'none'})" for p in guessed
            )
            + ". Name one with --style, or fix it in the recipe as <model>:<register>."
        )
    lines += ["", "## The blend, measured", render_profile(profile)]
    if uncounted:
        lines += ["", *(f"Note: {line}." for line in uncounted)]
    if conflicts:
        lines += [
            "",
            "## Where the sources are too far apart to average",
            "Do not aim between them: choose one source's figure and keep to it through the text. "
            "The check will report it; leave that one, and say which source you followed.",
            *(f"- {line}" for line in conflicts),
        ]
    origins = [origin.read_model() for _, origin, _ in parts]
    lines += ["", *_blend_note_lines(store, parts, profile["sources"])]
    lines += [
        "## Examples, each by the source it names",
        *_example_lines(found),
        "",
        *_check_lines(store.name, chosen["register"]),
        "",
        *_blend_use_lines(origins),
    ]
    return {
        "ok": True,
        "summary": f"brief for the blend {store.name}, {chosen['register']} ({chosen['how']})",
        "model": store.name,
        "register": chosen["register"],
        "how": chosen["how"],
        "provisional": profile["provisional"],
        "sources": profile["sources"],
        "basis": list(dict.fromkeys(_basis(meta) for meta in origins)),
        "warnings": [*conflicts, *uncounted],
        "text": "\n".join(lines),
    }


def _blend_note_lines(
    store: ModelStore,
    parts: Sequence[tuple[str, ModelStore, Any]],
    weighed: Sequence[Mapping[str, Any]],
) -> list[str]:
    """Every note that applies, whole, under its source's name, the heaviest source first."""
    own = store.read_notes(GENERAL).strip()
    blocks = [f"### On the blend itself\n{own}"] if own else []
    seen = set()
    for (name, origin, _), source in sorted(
        zip(parts, weighed), key=lambda pair: -pair[1]["weight"]
    ):
        for scope in (GENERAL, name.partition(":")[2]):
            text = origin.read_notes(scope).strip()
            if text and (origin.name, scope) not in seen:
                seen.add((origin.name, scope))
                part = show_share(source["weight"])
                blocks.append(f"### From {origin.name} ({scope}), {part}\n{text}")
    if not blocks:
        return []
    return [
        "## Notes",
        "Notes are rules in prose and were not merged. Where two observations contradict each "
        "other, the one that comes first here wins, and you tell the user which you set aside. A "
        "hypothesis never wins over an observation, whichever source it is from and wherever it "
        "stands: do not act on it alone. Record a "
        f'choice that should last: penlike note {store.name} "..." --source <who decided>',
        "",
        "\n\n".join(blocks),
        "",
    ]


def _blend_use_lines(origins: Sequence[Mapping[str, Any]]) -> list[str]:
    """On what basis a blend may be used: every source's condition, each one kept.

    The result is an author's own only when every source is that one author: the same
    model, or models that share one of the author's addresses.
    """
    by_name = {m["name"]: m for m in origins}
    own = all(m.get("basis") == "self" and m.get("kind") == "person" for m in origins)
    if own and (len(by_name) == 1 or set.intersection(*(set(m.get("me") or ()) for m in origins))):
        return [
            "This is a blend of an author's own styles. What is written with it is theirs to "
            "approve before it is sent."
        ]
    return [
        _RESPONSIBLE_USE,
        "Do not present the result as the writing of any of its sources. Each source has its "
        "own condition, and all of them hold:",
        *(
            f"- {name}, {_basis(meta)}: {_CONDITIONS[_basis(meta)]}."
            for name, meta in by_name.items()
        ),
    ]


def measure(text: str) -> dict:
    """Measure one text's style, on its own: lengths, punctuation, habits, greeting and closing."""
    found = _measure(text)
    lean = {
        k: found[k]
        for k in (
            "n_words",
            "n_sentences",
            "scalars",
            "presence",
            "greeting",
            "signoff",
            "signature",
        )
    }
    lines = [f"{found['n_words']} words, {found['n_sentences']} sentences"]
    lines += [
        f"{name}: {show_figure(name, value)}"
        for name, value in found["scalars"].items()
        if value is not None
    ]
    lines += [f"{name}: yes" for name, value in found["presence"].items() if value]
    return {"ok": True, "summary": lines[0], **lean, "text": "\n".join(lines)}


def check(
    text: str,
    *,
    like: str | None = None,
    style: str | None = None,
    channel: str | None = None,
    to: list[str] | None = None,
    audience: str | None = None,
    reply: bool = False,
    threshold: float = 2.0,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Measure a draft against the author's register and list what differs.

    Each discrepancy gives the draft's figure and the author's usual one, so it can
    be acted on. ``ok`` is true when nothing differs by more than ``threshold`` of
    the author's own spread. Passing the check means the measurable surface
    matches; it does not mean the draft would pass for the author's.

    Against a blend, the discrepancies are from the weighted averages, and the
    function-word distance is given to each source on its own. A source with too few
    texts is not checked against and is named; when that is all of them, ``ok`` is false.
    """
    if not text or not text.strip():
        raise PenlikeError("there is no draft to check: the text is empty")
    chosen = route(
        like=like,
        style=style,
        channel=channel,
        to=to,
        audience=audience,
        reply=reply,
        data_dir=data_dir,
        files=files,
    )
    if "sources" in chosen:
        return _blend_check(text, chosen, threshold=threshold, data_dir=data_dir, files=files)
    store = _store(chosen["model"], data_dir=data_dir, files=files)
    _, norm = _built(store)
    profile = store.read_profile(chosen["register"]) or {}
    result = compare(_measure(text), profile, norm=norm, threshold=threshold)
    found = result["discrepancies"]
    lines = [f"checked against {store.name}, register {chosen['register']} ({chosen['how']})"]
    lines += [f"- {d['message']}" for d in found] or [
        "nothing measurable differs from the author's usual"
    ]
    lines.append(_distance_line(result["function_word_distance"]))
    if result["provisional"]:
        lines.append("the register rests on little text, so these figures are rough")
    return {
        "ok": not found,
        "summary": f"{len(found)} discrepancies against {chosen['register']}",
        "model": store.name,
        "register": chosen["register"],
        **result,
        "text": "\n".join(lines),
    }


def _distance_line(distance: Mapping[str, Any] | None, *, to: str = "") -> str:
    """The function-word distance in words; ``to`` names the source of a blend."""
    title = "function-word distance" + (f" to {to}" if to else "")
    if not distance:
        return f"{title}: not measured (the draft or the register is too short for it)"
    own = distance["own"]
    verdict = "within" if distance["within_own_range"] else "outside"
    return (
        f"{title} {plain_number(distance['value'])}: {verdict} the range of the author's own "
        f"texts (mean {plain_number(own['mean'])}, spread {plain_number(own['sd'])}, over {own['n']} texts)"
    )


def _blend_check(
    text: str, chosen: Mapping[str, Any], *, threshold: float, data_dir: Any, files: Any
) -> dict:
    blended, parts = _blend_profile(chosen, data_dir=data_dir, files=files)
    measured = _measure(text)
    result = compare(measured, blended, threshold=threshold)
    # Each author's function words were scored against that author's own texts, so the
    # distances have no common scale and are reported side by side, never averaged.
    distances = {
        name: compare(measured, profile, norm=_built(store)[1])["function_word_distance"]
        for name, store, profile in parts
    }
    found, conflicts, uncounted = (
        result["discrepancies"], conflict_lines(blended), uncounted_lines(blended)
    )  # fmt: skip
    unchecked = blended["uncounted"]["figures"]["sources"]
    checked = len(unchecked) < len(parts)
    recipe = ", ".join(f"{show_share(s['weight'])} {s['source']}" for s in blended["sources"])
    lines = [f"checked against the blend {chosen['model']}: {recipe} ({chosen['how']})"]
    lines += [f"- {d['message']}" for d in found]
    if checked and not found:
        lines.append("nothing measurable differs from the blend")
    lines += [f"{'warning' if checked else 'not checked'}: {line}" for line in uncounted]
    if conflicts:
        labels = [c["label"] for group in blended["conflicts"].values() for c in group]
        lines.append(
            "warning: the sources are too far apart to average on: "
            + "; ".join(labels)
            + ". There, follow the one source the brief led you to, and leave what is reported"
        )
    lines += [_distance_line(distance, to=name) for name, distance in distances.items()]
    if result["provisional"]:
        lines.append("a source rests on little text, so these figures are rough")
    return {
        "ok": checked and not found,
        "summary": f"{len(found)} discrepancies against the blend {chosen['model']}"
        + ("" if checked else "; its figures were not checked, for want of texts"),
        "model": chosen["model"],
        "register": chosen["register"],
        **result,
        "function_word_distance_by_source": distances,
        "sources": blended["sources"],
        "unchecked": unchecked,
        "warnings": [*conflicts, *uncounted],
        "text": "\n".join(lines),
    }


@host_mutating
def batches(
    model: str,
    *,
    register: str | None = None,
    size: int = 30,
    data_dir: str | None = None,
    files: MutableMapping | None = None,
) -> dict:
    """Write a register's texts into batch files for reader agents, and return their paths.

    The files go under the data root (``work/<model>/``), never into a project
    folder. Each holds ``size`` texts with their ids, so that a note can cite them.
    This run's old batch files (``<register>-batch-NNN.md``; every register's when no
    ``register`` is given) are replaced; any other file in that folder (a URL list, a
    note, another register's batches) is left alone.
    """
    store = _store(model, data_dir=data_dir, files=files)
    members = [d for d in _live(store.read_docs()) if not register or d.get("register") == register]
    if not members:
        raise PenlikeError("no texts to batch; build the model, or check the register name")
    members.sort(key=lambda d: (d.get("register") or "", d.get("date") or ""))
    prefix = store.work_prefix
    own = re.compile(  # this run's own batch files, directly in the folder: nothing else
        rf"^{re.escape(prefix)}{re.escape(register) if register else '[^/]+'}-batch-\d{{3,}}\.md$"
    )
    for key in [k for k in store.files if own.match(k)]:
        del store.files[key]
    written = []
    for index in range(0, len(members), size):
        chunk = members[index : index + size]
        rid = register or "all"
        key = f"{prefix}{rid}-batch-{index // size + 1:03d}.md"
        blocks = [
            f"## doc:{d['id']}\nregister: {d.get('register')}\ndate: {(d.get('date') or 'undated')[:10]}\n"
            f"readers: {len(d.get('to', []))}\n\n{d['text']}\n"
            for d in chunk
        ]
        title = store.batch_title(index // size + 1)
        store.files[key] = f"{title}\n\n" + "\n---\n\n".join(blocks)
        written.append(key)
    root = _data_dir(data_dir) if files is None else None
    paths = [str(root / key) if root else key for key in written]
    return {
        "ok": True,
        "summary": f"wrote {len(paths)} batch files ({len(members)} texts)",
        "paths": paths,
        "text": "\n".join(paths),
    }


@host_mutating
def install_skills(*, target: str | None = None, write: bool = False) -> dict:
    """Link the skills and agents shipped with penlike into an agent host's folders.

    The target defaults to ``~/.claude``. Without ``write`` it only says what it would do.

    >>> result = install_skills()
    >>> result["dry_run"], len(result["skills"]) > 0
    (True, True)
    """
    from importlib.resources import files as resource_files
    from pathlib import Path

    base = Path(str(resource_files("penlike.data")))
    host = Path(target).expanduser() if target else Path.home() / ".claude"
    actions = []
    for kind, pattern in (("skills", "*/SKILL.md"), ("agents", "*.md")):
        for found in sorted((base / kind).glob(pattern)):
            item = found.parent if kind == "skills" else found
            link = host / kind / item.name
            state = "exists" if link.exists() or link.is_symlink() else "new"
            actions.append({"kind": kind, "name": item.name, "link": str(link), "state": state})
            if write and state == "new":
                link.parent.mkdir(parents=True, exist_ok=True)
                link.symlink_to(item)
    lines = [f"{a['kind']}/{a['name']}: {a['state']}" for a in actions]
    if not write:
        lines.append("nothing was changed; repeat with --write to link them")
    return {
        "ok": True,
        "summary": f"{len(actions)} skills and agents" + ("" if write else " (dry run)"),
        "dry_run": not write,
        "target": str(host),
        "skills": actions,
        "text": "\n".join(lines),
    }


#: The single list every surface is built from.
TOOLS = [
    models, new, blend, use, show, remove,
    sources, gather, docs, exclude, screen,
    build, registers, propose, register_add, register_edit, register_merge, assign,
    note, notes, guide, guide_add,
    route, exemplars, brief, measure, check,
    batches, install_skills,
]  # fmt: skip
