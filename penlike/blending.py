"""Blends: a recipe that names several models and how much of each to use.

A blend is a model of kind ``blend``. It is saved as its recipe only: the names of its
sources, a weight for each, and optionally the register to take from a source. It holds
no text, no figure and no copy of a source's notes. Everything else is worked out from
the sources each time the blend is used, so a source that is rebuilt changes the blend,
and one that is removed stops it with an error.

What code does and what is left to the reader of the brief:

- figures (lengths, rates, shares of texts) are averaged by weight, in
  :func:`penlike.profile.blend_profiles`;
- where the average describes no source, code finds it and says so
  (:func:`conflict_lines`);
- notes are prose and are never merged. They are shown whole under their source's name,
  heaviest source first, and whoever writes settles a contradiction by that order.

>>> recipe = [parse_source("ada=3"), parse_source("grace:document")]
>>> [(source_name(s), share) for s, share in zip(recipe, shares(recipe))]
[('ada', 0.75), ('grace:document', 0.25)]
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from penlike.base import PenlikeError, check_name
from penlike.profile import show_by_source, show_figure, show_share

__all__ = [
    "BLEND",
    "conflict_lines",
    "describe_recipe",
    "parse_source",
    "read_style",
    "shares",
    "source_name",
    "split_count",
    "uncounted_lines",
    "write_style",
]

#: The kind of a model that is a recipe over other models.
BLEND = "blend"


def parse_source(spec: str) -> dict[str, Any]:
    """Read one source of a blend, written ``model``, ``model=2`` or ``model:register=2``.

    A weight counts relative to the others; without one it is 1.

    >>> parse_source("ada:email.one=0.5")
    {'model': 'ada', 'register': 'email.one', 'weight': 0.5}
    >>> parse_source("ada=0")
    Traceback (most recent call last):
        ...
    penlike.base.PenlikeError: the weight in 'ada=0' must be a number above zero
    """
    named, has_weight, number = str(spec).strip().partition("=")
    model, has_register, register = named.partition(":")
    check_name(model)
    if has_register:
        check_name(register)
    try:
        weight = float(number) if has_weight else 1.0
    except ValueError:
        weight = math.nan
    if not (math.isfinite(weight) and weight > 0):
        raise PenlikeError(f"the weight in {spec!r} must be a number above zero")
    return {"model": model, "register": register or None, "weight": weight}


def source_name(source: Mapping[str, Any]) -> str:
    """A source as it is written in a recipe, without its weight."""
    register = source.get("register")
    return f"{source['model']}:{register}" if register else source["model"]


def shares(sources: Sequence[Mapping[str, Any]]) -> list[float]:
    """The weights as parts of one, whatever they sum to. Never rounded: rounding is for display.

    >>> shares([parse_source("ada=1e308"), parse_source("grace=1e308")])
    Traceback (most recent call last):
        ...
    penlike.base.PenlikeError: the weights are too large, or too far apart, to add up; use ...
    """
    total = sum(s["weight"] for s in sources)
    found = [s["weight"] / total for s in sources]
    if not (math.isfinite(total) and all(found)):
        raise PenlikeError(
            "the weights are too large, or too far apart, to add up; use small numbers, as in 2 and 1"
        )
    return found


def describe_recipe(sources: Sequence[Mapping[str, Any]]) -> str:
    """A recipe in one line.

    >>> describe_recipe([parse_source("ada=2"), parse_source("grace=2")])
    '50% ada, 50% grace'
    """
    return ", ".join(
        f"{show_share(share)} {source_name(s)}" for s, share in zip(sources, shares(sources))
    )


def write_style(chosen: Sequence[tuple[str, str]]) -> str:
    """The ``style`` that names one register for each source of a blend.

    >>> write_style([("ada", "email.one"), ("grace", "document")])
    'ada:email.one+grace:document'
    """
    return "+".join(f"{model}:{register}" for model, register in chosen)


def read_style(style: str | None, models: Sequence[str]) -> list[tuple[str, str]] | None:
    """Read what :func:`write_style` wrote, or ``None`` when ``style`` is a plain name.

    >>> read_style("ada:email.one+grace:document", ["ada", "grace"])
    [('ada', 'email.one'), ('grace', 'document')]
    >>> read_style("email.one", ["ada", "grace"]) is None
    True
    """
    pairs = [part.strip().partition(":") for part in (style or "").split("+")]
    if not all(register and model in models for model, _, register in pairs):
        return None
    return [(model, register) for model, _, register in pairs]


def split_count(n: int, parts: Sequence[float]) -> list[int]:
    """Divide ``n`` examples by weight, with one for every source when there are enough.

    >>> split_count(5, [0.5, 0.5]), split_count(5, [0.95, 0.05]), split_count(1, [0.4, 0.6])
    ([3, 2], [4, 1], [0, 1])
    """
    counts = [int(n >= len(parts))] * len(parts)
    while sum(counts) < n:
        # The next one goes to the source furthest below its part.
        behind = [part * n - count for part, count in zip(parts, counts)]
        counts[behind.index(max(behind))] += 1
    return counts


def conflict_lines(profile: Mapping[str, Any]) -> list[str]:
    """Where the sources of a blended profile are too far apart for their average to mean anything."""
    weight = {s["source"]: s["weight"] for s in profile["sources"]}
    lines = [
        f"{c['label']}: {show_by_source(c['feature'], c['by_source'])}. The blend's "
        f"{show_figure(c['feature'], c['blend'])} is outside the usual range of every source: "
        "nobody in this blend writes that way"
        for c in profile["conflicts"]["figures"]
    ]
    lines += [
        f"{c['label']}: in {show_by_source(c['feature'], c['by_source'])} of texts. One text "
        f"either has it or not: follow {max(c['by_source'], key=weight.__getitem__)}, the "
        "heaviest of them"
        for c in profile["conflicts"]["habits"]
    ]
    return lines


def uncounted_lines(profile: Mapping[str, Any]) -> list[str]:
    """Which sources of a blended profile have too few texts to be averaged or checked against."""
    n_docs = {s["source"]: s["n_docs"] for s in profile["sources"]}
    figures, habits = profile["uncounted"]["figures"], profile["uncounted"]["habits"]

    def named(labels: Sequence[str]) -> str:
        return ", ".join(f"{label} ({n_docs[label]})" for label in labels)

    if len(figures["sources"]) == len(n_docs):
        return [
            f"no source has enough texts to check a draft against ({figures['needs']} or more): "
            f"{named(figures['sources'])}. The averages are rough"
        ]
    lines = []
    if figures["sources"]:
        lines.append(
            f"too few texts to count ({figures['needs']} or more are needed): "
            f"{named(figures['sources'])}. The figures and the check rest on the other sources"
        )
    if few := [label for label in habits["sources"] if label not in figures["sources"]]:
        lines.append(
            f"too few texts to count habits such as greetings or lists ({habits['needs']} or "
            f"more are needed): {named(few)}"
        )
    return lines
