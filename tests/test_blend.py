"""Blends of invented authors: one recipe, used wherever one model is."""

import json

import pytest

import penlike
from penlike.base import PenlikeError
from tests.corpus import FRIEND, fictional_corpus, fictional_essays

OUTSIDER = "zebra-crossing"  # in every text and note of a model that is in no blend
PINNED = ["quinn:email.one=1", "essayist:document=1"]


def _make(name, docs, *, files, tmp_path, **options):
    source = tmp_path / f"{name}.jsonl"
    source.write_text("\n".join(json.dumps(d) for d in docs), encoding="utf-8")
    penlike.new(name, files=files, **options)
    penlike.gather(name, "jsonl", [str(source)], files=files)
    penlike.build(name, files=files)


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    """Three built models: the casual Quinn, a published essayist, and an outsider."""
    store, tmp_path = {}, tmp_path_factory.mktemp("corpora")
    _make("quinn", fictional_corpus(), files=store, tmp_path=tmp_path, me=["quinn@example.org"])
    essays = fictional_essays(n_texts=12)
    _make("essayist", essays, files=store, tmp_path=tmp_path, kind="corpus", basis="public")
    marked = [{**d, "text": f"{d['text']} {OUTSIDER}"} for d in fictional_corpus(seed=3)]
    _make("outsider", marked, files=store, tmp_path=tmp_path, basis="consent")
    penlike.note("outsider", f"Says {OUTSIDER} often.", source="doc:1", files=store)
    return store


@pytest.fixture
def files(built):
    """The models, built once and copied for each test (the store holds only text)."""
    return dict(built)


def _scalar(files, model, register, feature="sentence_len_mean"):
    return penlike.ModelStore(model, files=files).read_profile(register)["scalars"][feature]


def test_weights_need_not_sum_to_one(files):
    made = penlike.blend("mix", ["quinn:email.one=6", "essayist:document=2"], files=files)
    assert "75% quinn:email.one, 25% essayist:document" in made["summary"]
    brief = penlike.brief(like="mix", files=files)
    assert [s["weight"] for s in brief["sources"]] == [0.75, 0.25]
    assert "# Writing in the blend mix: 75% quinn:email.one, 25% essayist" in brief["text"]
    from penlike.tools import _blend_profile

    profile, _ = _blend_profile(penlike.route(like="mix", files=files), data_dir=None, files=files)
    ours, theirs = _scalar(files, "quinn", "email.one"), _scalar(files, "essayist", "document")
    combined = profile["scalars"]["sentence_len_mean"]
    assert combined["mean"] == pytest.approx(0.75 * ours["mean"] + 0.25 * theirs["mean"], abs=1e-3)
    assert min(ours["sd"], theirs["sd"]) <= combined["sd"] <= max(ours["sd"], theirs["sd"])
    # The same proportions in other numbers are the same blend.
    penlike.blend("mix2", ["quinn:email.one=0.3", "essayist:document=0.1"], files=files)
    again = penlike.brief(like="mix2", files=files)
    assert again["text"].replace("mix2", "mix") == brief["text"]


@pytest.mark.parametrize("weight", ["0", "-1", "nan", "inf", "much", ""])
def test_a_weight_is_a_number_above_zero(files, weight):
    with pytest.raises(PenlikeError, match="above zero"):
        penlike.blend("mix", ["quinn", f"essayist={weight}"], files=files)
    assert not penlike.ModelStore("mix", files=files).exists()


def test_recipes_that_are_refused(files):
    def refused(sources, match, name="mix"):
        with pytest.raises(PenlikeError, match=match):
            penlike.blend(name, sources, files=files)

    refused(["quinn"], "two sources or more")
    refused([], "two sources or more")
    refused(["quinn", "nobody"], "no model named 'nobody'")
    refused(["quinn:sonnet", "essayist"], "registers are")
    refused(["quinn", "quinn"], "given twice")
    refused(["quinn", "quinn:email.one"], "given twice")
    refused(["quinn:email.one", "quinn:email.one"], "given twice")
    refused(["quinn", "essayist"], "is a model with texts", name="outsider")
    penlike.blend("mix", ["quinn", "essayist"], files=files)
    refused(["mix", "outsider"], "itself a blend", name="nested")


def test_two_registers_of_one_model_can_be_blended(files):
    penlike.blend("two", ["quinn:email.one", "quinn:email.many=3"], files=files)
    brief = penlike.brief(like="two", files=files)
    assert brief["register"] == "quinn:email.one+quinn:email.many"
    assert "approve before it is sent" in brief["text"]  # an author's own styles stay theirs
    assert penlike.check("Hi Mira,\n\nok.\n\nCheers,\nQ", like="two", files=files)["model"] == "two"


def test_a_blend_is_a_recipe_and_holds_nothing_else(files):
    before = set(files)
    penlike.blend("mix", PINNED, files=files)
    penlike.brief(like="mix", files=files)
    penlike.check("A short draft.", like="mix", files=files)
    assert set(files) - before == {"models/mix/model.json"}
    assert set(json.loads(files["models/mix/model.json"])) == {
        "name", "kind", "description", "sources", "created", "changed",
    }  # fmt: skip


def test_the_brief_holds_its_sources_and_nobody_else(files):
    penlike.note("quinn", "Starts with the answer.", source="doc:1", files=files)
    excluded = next(
        d
        for d in penlike.ModelStore("quinn", files=files).read_docs()
        if d["register"] == "email.one"
    )
    penlike.exclude("quinn", [excluded["id"]], files=files)
    penlike.build("quinn", files=files)
    penlike.blend("mix", ["quinn:email.one=3", "essayist"], files=files)
    brief = penlike.brief(like="mix", n=100, files=files)
    assert OUTSIDER not in brief["text"] and FRIEND not in brief["text"]
    assert excluded["id"] not in brief["text"]
    shown = penlike.exemplars(like="mix", n=100, files=files)["exemplars"]
    texts = {
        name: {d["id"]: d["text"] for d in penlike.ModelStore(name, files=files).read_docs()}
        for name in ("quinn", "essayist")
    }
    assert {d["author"] for d in shown} == {"quinn:email.one", "essayist:document"}
    for example in shown:
        model = example["author"].partition(":")[0]
        # An excerpt is whole paragraphs of its text.
        assert all(p in texts[model][example["id"]] for p in example["text"].split("\n\n"))
        assert f'id="{example["id"]}"' in brief["text"]
    assert 'author="essayist:document"' in brief["text"]
    assert "Signatures" not in brief["text"] and "Quinn Avery" not in brief["text"]


def test_examples_are_shared_out_by_weight(files):
    penlike.blend("mix", ["quinn:email.one=3", "essayist:document=2"], files=files)
    found = penlike.exemplars(like="mix", n=5, files=files)["exemplars"]
    assert [d["author"] for d in found].count("quinn:email.one") == 3 and len(found) == 5
    alone = penlike.exemplars(like="mix", n=1, files=files)["exemplars"]
    assert [d["author"] for d in alone] == ["quinn:email.one"]


def test_far_apart_sources_are_warned_about(files):
    penlike.blend("mix", PINNED, files=files)
    brief = penlike.brief(like="mix", files=files)
    warned = " ".join(brief["warnings"])
    assert "words per sentence" in warned and "nobody in this blend" in warned
    assert "a greeting line" in warned and "follow quinn:email.one" in warned
    assert "too far apart to average" in brief["text"]
    assert penlike.check("A draft.", like="mix", files=files)["warnings"] == brief["warnings"]
    # The heavier source carries the average back into its own range.
    penlike.blend("mix", ["quinn:email.one=99", "essayist:document=1"], files=files)
    assert "words per sentence" not in " ".join(penlike.brief(like="mix", files=files)["warnings"])


def test_like_sources_raise_no_warning(files):
    penlike.blend("near", ["quinn:email.one", "outsider:email.one"], files=files)
    brief = penlike.brief(like="near", files=files)
    assert brief["warnings"] == [] and "too far apart" not in brief["text"]


def test_conflicting_notes_are_kept_attributed_and_ordered(files):
    penlike.note("quinn", "Never uses a semicolon.", source="doc:1", files=files)
    penlike.note("essayist", "Joins clauses with semicolons.", source="doc:2", files=files)
    penlike.blend("mix", ["quinn:email.one=1", "essayist:document=2"], files=files)
    text = penlike.brief(like="mix", files=files)["text"]
    heavy, light = text.index("### From essayist (general), 67%"), text.index("### From quinn")
    assert heavy < text.index("Joins clauses") < light < text.index("Never uses a semicolon")
    assert "the one that comes first here wins" in text
    # A choice recorded on the blend itself comes before both.
    penlike.note("mix", "Semicolons are fine here.", source="the user", files=files)
    text = penlike.brief(like="mix", files=files)["text"]
    assert text.index("### On the blend itself") < text.index("### From essayist")
    assert "Semicolons are fine" in penlike.notes("mix", files=files)["text"]
    penlike.blend("mix", ["quinn:email.one=1", "essayist:document=1"], files=files)
    assert "Semicolons are fine" in penlike.notes("mix", files=files)["text"]


def test_a_changed_source_changes_the_blend(files, tmp_path):
    penlike.blend("mix", PINNED, files=files)
    before = penlike.brief(like="mix", files=files)["text"]
    more = tmp_path / "more.jsonl"
    new = {**fictional_corpus()[0], "text": "Hi Mira,\n\nA new one, for the test.\n\nCheers,\nQ"}
    more.write_text(json.dumps(new))
    penlike.gather("quinn", "jsonl", [str(more)], files=files)
    with pytest.raises(PenlikeError, match="penlike build quinn"):
        penlike.brief(like="mix", files=files)
    shown = penlike.show("mix", files=files)
    assert not shown["ok"] and "cannot be used" in shown["text"]
    penlike.build("quinn", files=files)
    after = penlike.brief(like="mix", files=files)["text"]
    assert "(14 texts," in before and "(15 texts," in after


def test_a_removed_source_stops_the_blend(files):
    penlike.blend("mix", PINNED, files=files)
    planned = penlike.remove("essayist", files=files)
    assert planned["used_by"] == ["mix"] and "mix" in planned["summary"]
    penlike.remove("essayist", yes=True, files=files)
    for use in (
        lambda: penlike.brief(like="mix", files=files),
        lambda: penlike.check("A draft.", like="mix", files=files),
    ):
        with pytest.raises(PenlikeError, match="blend 'mix' cannot use 'essayist'"):
            use()
    assert "no model named 'essayist'" in penlike.show("mix", files=files)["text"]
    assert penlike.models(files=files)["ok"]
    penlike.remove("mix", yes=True, files=files)
    assert penlike.brief(like="quinn", files=files)["ok"]


def test_a_register_that_is_gone_is_not_replaced_by_a_similar_one(files):
    docs = penlike.ModelStore("quinn", files=files).read_docs()
    ids = [d["id"] for d in docs if d["register"] == "email.one"]
    penlike.register_add("quinn", "email.one-close", ids=ids[:7], files=files)
    penlike.blend("mix", PINNED, files=files)
    penlike.register_merge("quinn", "email.one", "email.many", files=files)
    with pytest.raises(PenlikeError, match="'email.one' is gone"):
        penlike.brief(like="mix", files=files)


def test_routing_is_per_source_and_the_brief_says_what_is_a_guess(files):
    penlike.blend("mix", ["quinn=2", "essayist"], files=files)
    routed = penlike.route(like="mix", channel="email", audience="many", files=files)
    assert routed["register"] == "quinn:email.many+essayist:document"
    assert [s["how"] for s in routed["sources"]] == ["situation", "fallback"]
    assert routed["how"] == "fallback"
    brief = penlike.brief(like="mix", channel="email", audience="many", files=files)
    assert "A register is a guess for: essayist" in brief["text"]
    # The register the brief names is a style the check takes.
    assert f"--style {brief['register']}" in brief["text"]
    checked = penlike.check("A draft.", like="mix", style=brief["register"], files=files)
    assert checked["register"] == brief["register"]
    one = penlike.route(like="mix", style="github.post", files=files)
    assert one["register"] == "quinn:github.post+essayist:document"
    for wrong in ("sonnet", "outsider:email.one", "quinn:email.one+outsider:email.one"):
        with pytest.raises(PenlikeError, match="names no register"):
            penlike.route(like="mix", style=wrong, files=files)


def test_a_pinned_register_is_not_moved_by_a_style(files):
    penlike.blend("mix", PINNED, files=files)
    assert penlike.route(like="mix", channel="email", audience="many", files=files)["how"] == "named"
    for style in ("email.many", "quinn:email.many"):
        with pytest.raises(PenlikeError, match="names no register"):
            penlike.route(like="mix", style=style, files=files)


def test_the_check_measures_against_the_blend(files):
    penlike.blend("mix", PINNED, files=files)
    draft = " ".join(["This is a draft of the text, and it is as plain as it can be."] * 12)
    found = penlike.check(draft, like="mix", files=files)
    assert "checked against the blend mix: 50% quinn:email.one" in found["text"]
    levels = [d for d in found["discrepancies"] if d["kind"] == "level"]
    assert levels and all("the blend's" in d["message"] for d in levels)
    assert all("essayist:document" in d["message"] for d in levels)
    assert found["function_word_distance"] is None
    assert set(found["function_word_distance_by_source"]) == {"quinn:email.one", "essayist:document"}
    assert found["function_word_distance_by_source"]["essayist:document"]["value"] > 0


def test_a_blend_is_held_to_its_strictest_source(files):
    def basis(name):
        return penlike.show(name, files=files)["model"]["basis"]

    penlike.blend("a", ["quinn", "outsider"], files=files)
    penlike.blend("b", ["quinn", "outsider", "essayist"], files=files)
    assert (basis("a"), basis("b")) == ("consent", "public")
    text = penlike.brief(like="b", files=files)["text"]
    assert "Responsible use:" in text and "quinn: self, outsider: consent, essayist: public" in text
    assert "strictest, public" in text and "approve before it is sent" not in text
    # A source with no recorded basis is stricter than any.
    store = penlike.ModelStore("outsider", files=files)
    store.write_model({k: v for k, v in store.read_model().items() if k != "basis"})
    assert basis("b") is None
    assert "strictest, not recorded" in penlike.brief(like="b", files=files)["text"]


def test_verbs_that_need_texts_refuse_a_blend(files):
    penlike.blend("mix", PINNED, files=files)
    before = dict(files)
    for verb in (
        lambda: penlike.gather("mix", "jsonl", [], files=files),
        lambda: penlike.build("mix", files=files),
        lambda: penlike.build("quinn", reference="mix", files=files),
        lambda: penlike.docs("mix", files=files),
        lambda: penlike.registers("mix", files=files),
        lambda: penlike.propose("mix", files=files),
        lambda: penlike.batches("mix", files=files),
        lambda: penlike.screen("mix", files=files),
    ):
        with pytest.raises(PenlikeError, match="is a blend.*quinn, essayist"):
            verb()
    assert files == before


def test_changing_a_blend_says_what_it_was(files):
    penlike.blend("mix", PINNED, description="half and half", files=files)
    changed = penlike.blend("mix", ["quinn=3", "essayist=1"], files=files)
    assert "changed the blend 'mix': 75% quinn" in changed["summary"]
    assert "was 50% quinn:email.one" in changed["summary"]
    listed = {m["name"]: m for m in penlike.models(files=files)["models"]}
    assert listed["mix"]["description"] == "half and half"
    assert "blend: 75% quinn, 25% essayist" in penlike.models(files=files)["text"]


def test_a_blend_can_be_the_default_and_runs_from_the_command_line(tmp_path):
    from tests.test_surfaces import _run

    data = tmp_path / "data"
    for name, docs in (("quinn", fictional_corpus()), ("essayist", fictional_essays())):
        source = tmp_path / f"{name}.jsonl"
        source.write_text("\n".join(json.dumps(d) for d in docs), encoding="utf-8")
        penlike.new(name, data_dir=str(data))
        penlike.gather(name, "jsonl", [str(source)], data_dir=str(data))
        penlike.build(name, data_dir=str(data))
    made = _run("blend", "mix", "quinn:email.one=2", "essayist", data_dir=data)
    assert made.returncode == 0 and "67% quinn:email.one, 33% essayist" in made.stdout, made.stderr
    assert _run("use", "mix", data_dir=data).returncode == 0
    assert "# Writing in the blend mix" in _run("brief", data_dir=data).stdout
    done = _run("check", "-", "--json", data_dir=data, stdin="Dear Sir,\n\nNo.\n\nRegards,\nQ")
    assert json.loads(done.stdout)["model"] == "mix", done.stderr
    refused = _run("build", "mix", data_dir=data)
    assert refused.returncode != 0 and "is a blend" in refused.stderr
