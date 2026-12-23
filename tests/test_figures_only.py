"""``brief --figures-only`` gives numbers and penlike's own words: nothing the author wrote."""

from __future__ import annotations

import json
import re

import pytest

import penlike
from penlike.base import PenlikeError
from penlike.features import FUNCTION_WORDS
from penlike.profile import LABELS

from tests.corpus import fictional_corpus

NAMES = ("mira", "tomas", "quinn", "zorblatt", "secretclient")


def _model(name, files, tmp_path):
    source = tmp_path / f"{name}.jsonl"
    source.write_text("\n".join(json.dumps(d) for d in fictional_corpus()), encoding="utf-8")
    penlike.new(name, me=["quinn@example.org"], description="for Zorblatt", files=files)
    penlike.gather(name, "jsonl", [str(source)], files=files)
    penlike.build(name, files=files)
    penlike.note(name, "Never mention Zorblatt.", source="the author", files=files)
    return files


@pytest.fixture
def files(tmp_path):
    return _model("secretclient", {}, tmp_path)


def _own_words(text):
    """The words of ``text`` that are neither a feature's label nor a listed function word."""
    known = set(re.findall(r"[a-z]+", " ".join(LABELS.values()).lower())) | set(FUNCTION_WORDS)
    return set(re.findall(r"[a-z]+", text.lower())) - known


def test_a_full_brief_names_people_and_a_figures_only_one_does_not(files):
    full = penlike.brief(files=files, n=0, channel="email")["text"].lower()
    assert {"tomas", "quinn", "zorblatt", "secretclient"} <= set(re.findall(r"[a-z]+", full))
    for channel in (None, "email", "github", "slack"):
        given = penlike.brief(files=files, figures_only=True, channel=channel)
        assert "words per sentence: typically" in given["text"]
        assert not [name for name in NAMES if name in json.dumps(given).lower()]


def test_every_word_given_is_penlike_s_own(files, tmp_path):
    """The same words come out for an author who wrote none of these texts."""
    other = {}
    source = tmp_path / "other.jsonl"
    docs = [
        {
            "text": f"Plum {i} gleams. "
            + "Otters nap near velvet kites. Brass lanterns hum; geese applaud! " * 4,
            "date": "2019-01-01",
            "channel": "email",
            "to": ["a@example.org"],
            "author": "z@example.org",
            "is_self": True,
        }
        for i in range(14)
    ]
    source.write_text("\n".join(map(json.dumps, docs)), encoding="utf-8")
    penlike.new("other", me=["z@example.org"], files=other)
    penlike.gather("other", "jsonl", [str(source)], files=other)
    penlike.build("other", files=other)
    ours = _own_words(penlike.brief(files=files, figures_only=True, channel="email")["text"])
    theirs = _own_words(penlike.brief(files=other, figures_only=True, channel="email")["text"])
    # what is left differs only by the sections one of them has: no word from a text
    texts = " ".join(d["text"] for d in fictional_corpus() + docs).lower()
    template = {"what", "sets", "this", "from", "here", "there", "higher", "lower", "used", "more"}
    assert not (ours ^ theirs) & set(re.findall(r"[a-z]+", texts)) - template


def test_a_blend_gives_its_average_and_not_its_sources(files, tmp_path):
    _model("quinntwo", files, tmp_path)
    penlike.blend("mix", ["secretclient=2", "quinntwo=1"], files=files)
    given = penlike.brief(like="mix", files=files, figures_only=True)
    assert "words per sentence: typically" in given["text"]
    assert not [n for n in (*NAMES, "quinntwo", "mix") if n in json.dumps(given).lower()]


@pytest.mark.parametrize("request_", [{"like": "nobody"}, {"style": "nothing"}])
def test_an_error_names_no_model_and_no_register(files, request_):
    with pytest.raises(PenlikeError) as said:
        penlike.brief(files=files, figures_only=True, **request_)
    assert not [n for n in (*NAMES, "email.one", "nobody") if n in str(said.value).lower()]
    assert said.value.__cause__ is None and said.value.__suppress_context__


@pytest.mark.parametrize(
    "damage", ["{not json: Zorblatt", '["Zorblatt"]', '{"scalars": "Zorblatt"}']
)
def test_a_damaged_profile_gives_the_same_error_and_no_detail(files, damage):
    for key in [k for k in files if "/profiles/" in k]:
        files[key] = damage.encode() if isinstance(files[key], bytes) else damage
    with pytest.raises(PenlikeError) as said:
        penlike.brief(files=files, figures_only=True, channel="email")
    assert "no figures to give" in str(said.value) and "orblatt" not in str(said.value)
    assert said.value.__suppress_context__
