"""What a build was told, and which registers were merged, holds for every later build."""

import json

import pytest

import penlike
from tests.corpus import fictional_corpus


def by_length(doc):
    """A filing rule of one's own: short texts and long ones."""
    return "short" if doc["words"] < 45 else "long"


RULE = "tests.test_build_settings:by_length"


def _gather(files, folder, docs, model="quinn"):
    source = folder / f"{len(files)}.jsonl"
    source.write_text("\n".join(json.dumps(d) for d in docs), encoding="utf-8")
    return penlike.gather(model, "jsonl", [str(source)], files=files)


@pytest.fixture
def model(tmp_path):
    files = {}
    penlike.new("quinn", files=files)
    _gather(files, tmp_path, fictional_corpus())
    penlike.new("others", files=files)
    _gather(files, tmp_path, fictional_corpus(seed=3), model="others")
    penlike.build("others", files=files)
    return files


def _registers(files):
    found = penlike.registers("quinn", files=files)["registers"]
    return {rid for rid, record in found.items() if record["n_docs"]}


def _reference(files, register):
    return penlike.ModelStore("quinn", files=files).read_profile(register)["reference"]


def _some(files, register, n=3):
    docs = penlike.ModelStore("quinn", files=files).read_docs()
    return [d["id"] for d in docs if d["register"] == register][:n]


def test_naming_and_merging_a_register_keep_the_rule_and_the_reference(model):
    penlike.build("quinn", situate=RULE, reference="others", files=model)
    assert _registers(model) == {"short", "long"}
    penlike.register_add("quinn", "board", ids=_some(model, "long"), files=model)
    assert _registers(model) == {"short", "long", "board"}
    assert _reference(model, "short") == "others"
    penlike.register_merge("quinn", "board", "long", files=model)
    assert _registers(model) == {"short", "long"}
    built = penlike.build("quinn", files=model)
    assert _registers(model) == {"short", "long"} and RULE in built["text"]


def test_an_empty_setting_goes_back_to_the_default(model):
    penlike.build("quinn", situate=RULE, reference="others", files=model)
    penlike.build("quinn", situate="", files=model)
    assert "email.one" in _registers(model) and _reference(model, "email.one") == "others"
    penlike.build("quinn", reference="", files=model)
    assert _reference(model, "email.one") == "the author's other registers"


def test_lam_is_kept(model):
    penlike.build("quinn", lam=0.01, files=model)
    penlike.build("quinn", files=model)
    assert penlike.ModelStore("quinn", files=model).read_model()["build"]["lam"] == 0.01


def test_a_function_is_kept_by_its_name_or_the_result_says_it_is_not(model):
    penlike.build("quinn", situate=by_length, files=model)
    penlike.build("quinn", files=model)
    assert _registers(model) == {"short", "long"}
    built = penlike.build("quinn", situate=lambda doc: "all", files=model)
    assert _registers(model) == {"all"} and "later builds will not use it" in built["text"]


def test_a_rule_in_a_file_is_found_from_any_folder(model, tmp_path, monkeypatch):
    (tmp_path / "rules.py").write_text("def one(doc):\n    return 'everything'\n")
    monkeypatch.chdir(tmp_path)
    penlike.build("quinn", situate="rules.py:one", files=model)
    monkeypatch.chdir(tmp_path.parent)
    penlike.build("quinn", files=model)
    assert _registers(model) == {"everything"}


@pytest.mark.parametrize("setting", ["situate", "reference"])
def test_a_setting_that_is_gone_stops_a_verb_before_it_changes_anything(model, tmp_path, setting):
    rules = tmp_path / "rules.py"
    rules.write_text("def one(doc):\n    return 'everything'\n")
    given = {"situate": f"{rules}:one"} if setting == "situate" else {"reference": "others"}
    penlike.build("quinn", **given, files=model)
    if setting == "situate":
        rules.write_text("")
    else:
        penlike.remove("others", yes=True, files=model)
    first = sorted(_registers(model))[0]
    before = dict(model)
    with pytest.raises(penlike.PenlikeError, match=f"--{setting} ''"):
        penlike.register_add("quinn", "board", ids=_some(model, first), files=model)
    if len(_registers(model)) > 1:
        with pytest.raises(penlike.PenlikeError, match=f"--{setting} ''"):
            penlike.register_merge("quinn", *sorted(_registers(model))[:2], files=model)
    assert dict(model) == before
    penlike.build("quinn", **{setting: ""}, files=model)


def _later(n=1):
    """A later reply on GitHub, which the default rule files under ``github.reply``."""
    return [
        {
            "text": f"The seventh buoy is adrift again, number {i}; I moved the rope.",
            "channel": "github",
            "reply": True,
            "is_self": True,
        }
        for i in range(n)
    ]


def test_a_merged_register_does_not_return_with_the_next_texts(model, tmp_path):
    penlike.build("quinn", files=model)
    penlike.register_merge("quinn", "github.reply", "github.post", files=model)
    _gather(model, tmp_path, _later(3))
    penlike.build("quinn", files=model)
    assert "github.reply" not in penlike.registers("quinn", files=model)["registers"]
    penlike.register_merge("quinn", "github.post", "email.many", files=model)
    penlike.build("quinn", files=model)
    assert _registers(model) == {"email.one", "email.many"}


def test_naming_a_merged_register_again_ends_the_merge(model, tmp_path):
    penlike.build("quinn", files=model)
    penlike.register_merge("quinn", "github.reply", "github.post", files=model)
    ids = _some(model, "github.post")
    penlike.register_add("quinn", "github.reply", ids=ids, files=model)
    _gather(model, tmp_path, _later(2))
    penlike.build("quinn", files=model)
    assert penlike.registers("quinn", files=model)["registers"]["github.reply"]["n_docs"] == 5


def test_merging_back_and_forth_ends_where_the_last_merge_says(model, tmp_path):
    penlike.build("quinn", files=model)
    penlike.register_merge("quinn", "github.reply", "github.post", files=model)
    penlike.register_add("quinn", "github.reply", ids=_some(model, "github.post"), files=model)
    penlike.register_merge("quinn", "github.post", "github.reply", files=model)
    _gather(model, tmp_path, _later(2))
    penlike.build("quinn", files=model)
    assert _registers(model) == {"email.one", "email.many", "github.reply"}


def test_a_parent_merged_into_its_own_part_leaves_no_register_within_itself(model):
    penlike.build("quinn", files=model)
    ids = _some(model, "email.one")
    penlike.register_add("quinn", "board", parent="email.one", ids=ids, files=model)
    penlike.register_merge("quinn", "email.one", "board", files=model)
    found = penlike.registers("quinn", files=model)["registers"]
    assert found["board"]["parent"] is None and "email.one" not in found


def test_a_register_merged_into_a_part_of_its_part_takes_its_place(model):
    penlike.build("quinn", files=model)
    for name, parent in (("board", "email.one"), ("minutes", "board")):
        ids = _some(model, "email.one")
        penlike.register_add("quinn", name, parent=parent, ids=ids, files=model)
    penlike.register_merge("quinn", "email.one", "minutes", files=model)
    found = penlike.registers("quinn", files=model)["registers"]
    assert found["minutes"]["parent"] is None and found["board"]["parent"] == "minutes"


BROKEN = {
    "raises": "def one(doc):\n    return doc['no such key']\n",
    "bad name": "def one(doc):\n    return 'no/such name'\n",
    "no name": "def one(doc):\n    return None\n",
    "syntax": "def one(doc:\n",
    "on loading": "raise ValueError('not today')\n",
}


@pytest.mark.parametrize("fault", BROKEN)
def test_a_rule_that_fails_stops_a_verb_before_it_changes_anything(model, tmp_path, fault):
    rules = tmp_path / "rules.py"
    rules.write_text("def one(doc):\n    return 'short' if doc['words'] < 45 else 'long'\n")
    penlike.build("quinn", situate=f"{rules}:one", files=model)
    rules.write_text(BROKEN[fault])
    before, ids = dict(model), _some(model, "long")
    for verb in (
        lambda: penlike.build("quinn", files=model),
        lambda: penlike.register_add("quinn", "board", ids=ids, files=model),
        lambda: penlike.register_merge("quinn", "short", "long", files=model),
    ):
        with pytest.raises(penlike.PenlikeError, match="--situate ''"):
            verb()
    with pytest.raises(penlike.PenlikeError) as caught:  # a rule just given is not the last one
        penlike.build("quinn", situate=f"{rules}:one", files=model)
    assert "last built" not in str(caught.value)
    assert dict(model) == before


def test_when_both_settings_are_gone_one_command_goes_back(model, tmp_path):
    rules = tmp_path / "rules.py"
    rules.write_text("def one(doc):\n    return 'everything'\n")
    penlike.build("quinn", situate=f"{rules}:one", reference="others", files=model)
    rules.unlink()
    penlike.remove("others", yes=True, files=model)
    with pytest.raises(penlike.PenlikeError, match="quinn --situate '' --reference ''"):
        penlike.build("quinn", files=model)
    penlike.build("quinn", situate="", reference="", files=model)
    assert "email.one" in _registers(model)


@pytest.mark.parametrize(
    ("given", "command"),
    [
        ({"situate": ""}, "penlike build quinn --situate '' --reference ''"),
        ({"reference": ""}, "penlike build quinn --situate '' --reference ''"),
        ({"reference": "third"}, "penlike build quinn --situate '' --reference third"),
        ({"situate": RULE}, f"penlike build quinn --situate {RULE} --reference ''"),
        ({"lam": 5}, "penlike build quinn --situate '' --reference '' --lam 5"),
        ({"situate": lambda doc: "all"}, "penlike build quinn --reference ''"),
    ],
)
def test_the_way_back_repeats_what_was_given(model, tmp_path, given, command):
    rules = tmp_path / "rules.py"
    rules.write_text("def one(doc):\n    return 'everything'\n")
    penlike.new("third", files=model)
    model["models/third/docs.jsonl"] = model["models/others/docs.jsonl"]
    penlike.build("third", files=model)
    penlike.build("quinn", situate=f"{rules}:one", reference="others", files=model)
    rules.unlink()
    penlike.remove("others", yes=True, files=model)
    with pytest.raises(penlike.PenlikeError) as caught:
        penlike.build("quinn", files=model, **given)
    by_function = callable(given.get("situate"))
    assert command in str(caught.value)
    assert by_function or str(caught.value).endswith(command)
    assert ("give it again" in str(caught.value)) == by_function
    if not by_function:
        flags = {"situate": "", "reference": "", **given}
        penlike.build("quinn", files=model, **flags)


def test_a_remembered_rule_that_fails_names_the_kind_of_error(model, tmp_path):
    rules = tmp_path / "rules.py"
    rules.write_text("def one(doc):\n    return 'all'\n")
    penlike.build("quinn", situate=f"{rules}:one", files=model)
    rules.write_text(BROKEN["raises"])
    with pytest.raises(penlike.PenlikeError, match="KeyError: 'no such key'"):
        penlike.build("quinn", files=model)
    rules.write_text(BROKEN["bad name"])
    with pytest.raises(penlike.PenlikeError) as caught:
        penlike.build("quinn", files=model)
    assert "PenlikeError" not in str(caught.value)


def test_a_register_an_earlier_version_left_within_itself_can_be_merged_into(model):
    penlike.build("quinn", files=model)
    store = penlike.ModelStore("quinn", files=model)
    records = store.read_registers()
    records["github.post"]["parent"] = "github.post"
    store.write_registers(records)
    penlike.register_merge("quinn", "github.reply", "github.post", files=model)
    found = penlike.registers("quinn", files=model)["registers"]
    assert found["github.post"]["parent"] is None and "github.reply" not in found


# What each of three registers is within, as an earlier version may have left it: the first is
# merged into the second.
@pytest.mark.parametrize(
    "parents",
    [
        (1, 0, None), (0, 0, None), (None, 1, None), (1, 1, None), (None, 2, 1),
        (None, 2, 0), (None, 2, 2), (1, 2, 0), (2, 0, 1),
    ],
)  # fmt: skip
def test_no_merge_leaves_a_register_within_itself(model, parents):
    names = ["email.one", "github.reply", "github.post"]
    penlike.build("quinn", files=model)
    store = penlike.ModelStore("quinn", files=model)
    records = store.read_registers()
    for name, parent in zip(names, parents):
        records[name]["parent"] = None if parent is None else names[parent]
    store.write_registers(records)
    penlike.register_merge("quinn", names[0], names[1], files=model)
    found = penlike.registers("quinn", files=model)["registers"]
    above, steps = found[names[1]]["parent"], 0
    while above and steps < 9:
        assert above != names[1] and above in found
        above, steps = found[above]["parent"], steps + 1


def test_merging_with_every_text_left_out_changes_nothing(model):
    penlike.build("quinn", files=model)
    store = penlike.ModelStore("quinn", files=model)
    store.write_docs([{**doc, "excluded": "by hand"} for doc in store.read_docs()])
    before = dict(model)
    with pytest.raises(penlike.PenlikeError, match="has no texts"):
        penlike.register_merge("quinn", "github.reply", "github.post", files=model)
    assert dict(model) == before


def test_a_function_of_a_script_is_not_kept_by_name(model, monkeypatch):
    import __main__

    def filing(doc):
        return "all"

    filing.__module__, filing.__qualname__ = "__main__", "filing"
    monkeypatch.setattr(__main__, "filing", filing, raising=False)
    for rule in (filing, "__main__:filing"):
        built = penlike.build("quinn", situate=rule, files=model)
        assert "later builds will not use it" in built["text"]
        assert penlike.ModelStore("quinn", files=model).read_model()["build"]["situate"] is None


def test_the_result_says_which_merges_it_followed(model, tmp_path):
    penlike.build("quinn", files=model)
    penlike.register_merge("quinn", "github.reply", "github.post", files=model)
    penlike.register_merge("quinn", "github.post", "email.many", files=model)
    _gather(model, tmp_path, _later(2))
    built = penlike.build("quinn", files=model)
    assert "github.reply was merged into email.many" in built["text"]
    assert _registers(model) == {"email.one", "email.many"}


def test_zero_is_a_lam_and_the_default_rule_leaves_it(model):
    penlike.build("quinn", lam=0, situate=RULE, files=model)
    penlike.build("quinn", situate="", files=model)
    kept = penlike.ModelStore("quinn", files=model).read_model()["build"]
    assert kept["lam"] == 0 and kept["situate"] is None


def test_a_model_from_before_builds_as_it_did(model):
    penlike.build("quinn", files=model)
    store = penlike.ModelStore("quinn", files=model)
    meta = store.read_model()
    del meta["build"]
    store.write_model(meta)
    penlike.build("quinn", files=model)
    assert {"email.one", "github.reply"} <= _registers(model)


def test_a_reference_with_figures_counted_the_earlier_way_asks_for_its_rebuild(model):
    store = penlike.ModelStore("others", files=model)
    stored = store.read_profile("_all")
    stored["norm"]["format"] = 1
    store.write_profile("_all", stored)
    with pytest.raises(penlike.PenlikeError, match="penlike build others"):
        penlike.build("quinn", reference="others", files=model)
    penlike.build("others", files=model)
    assert penlike.build("quinn", reference="others", files=model)["ok"]
