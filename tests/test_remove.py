"""Removing a model takes its texts everywhere penlike put them, on an invented author."""

import json
import os

import pytest

import penlike
from penlike.base import PenlikeError
from penlike.store import settings
from tests.corpus import fictional_corpus

MARK = "zebra-crossing"  # in every invented text, so a copy of one is easy to find


@pytest.fixture
def data_dir(tmp_path):
    """A data folder on disk with two models of the invented author."""
    source = tmp_path / "corpus.jsonl"
    docs = [{**d, "text": f"{d['text']} {MARK}"} for d in fictional_corpus()]
    source.write_text("\n".join(json.dumps(d) for d in docs), encoding="utf-8")
    root = tmp_path / "data"
    for name in ("quinn", "quinn.two"):
        penlike.new(name, me=["quinn@example.org"], data_dir=str(root))
        penlike.gather(name, "jsonl", [str(source)], data_dir=str(root))
        penlike.build(name, data_dir=str(root))
    return root


def _files(root):
    return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}


def _of(model, paths):
    return {p for p in paths if p.startswith((f"models/{model}/", f"work/{model}/"))}


def test_no_copy_of_a_text_is_left(data_dir):
    penlike.batches("quinn", size=5, data_dir=str(data_dir))
    penlike.batches("quinn", register="email.one", data_dir=str(data_dir))
    penlike.batches("quinn.two", data_dir=str(data_dir))
    before = _files(data_dir)
    assert len(_of("quinn", {p for p in before if p.startswith("work/")})) > 2

    planned = penlike.remove("quinn", data_dir=str(data_dir))
    assert planned["dry_run"] and _files(data_dir) == before
    assert set(planned["files"]) == _of("quinn", before) and planned["left"] == []
    assert all(key in planned["text"] for key in planned["files"])

    done = penlike.remove("quinn", yes=True, data_dir=str(data_dir))
    assert f"({len(planned['files'])} files)" in done["summary"] and done["left"] == []
    assert _files(data_dir) == before - _of("quinn", before)
    holding = {p for p in _files(data_dir) if MARK in (data_dir / p).read_text("utf-8")}
    assert holding and holding == _of("quinn.two", holding)


def test_other_files_of_the_work_folder_are_listed_and_stay(data_dir):
    penlike.batches("quinn", data_dir=str(data_dir))
    work = data_dir / "work" / "quinn"
    (work / "sub").mkdir()
    mine = {
        "work/quinn/urls.txt": "https://example.org/a\n",
        "work/quinn/notes-batch-2024.md": "my notes\n",  # named like a batch file
        "work/quinn/reading-batch-001.md": "# quinn, batch of letters to reread\n",
        "work/quinn/sub/all-batch-001.md": "# quinn, batch 1\n",
    }
    for key, text in mine.items():
        (data_dir / key).write_text(text, encoding="utf-8")

    planned = penlike.remove("quinn", data_dir=str(data_dir))
    assert set(planned["left"]) == {str(data_dir / key) for key in mine}
    assert all(path in planned["summary"] for path in planned["left"])
    done = penlike.remove("quinn", yes=True, data_dir=str(data_dir))
    assert set(done["left"]) == {str(data_dir / key) for key in mine}
    assert all(path in done["summary"] for path in done["left"])
    assert _of("quinn", _files(data_dir)) == set(mine)
    assert all((data_dir / k).read_text("utf-8") == text for k, text in mine.items())

    again = penlike.remove("quinn", yes=True, data_dir=str(data_dir))  # only these remain
    assert again["left"] == done["left"] and "(0 files)" in again["summary"]
    assert _of("quinn", _files(data_dir)) == set(mine)


class _Unreadable(dict):
    """A store that lists its batch files and cannot read them."""

    def __getitem__(self, key):
        if key.startswith("work/"):
            raise KeyError(key)
        return super().__getitem__(key)


def test_a_file_that_cannot_be_read_is_listed_and_stays():
    files = _Unreadable({"work/quinn/all-batch-001.md": "# quinn, batch 1\n"})
    penlike.new("quinn", me=["quinn@example.org"], files=files)
    done = penlike.remove("quinn", yes=True, files=files)
    assert done["left"] == ["work/quinn/all-batch-001.md"]
    assert _of("quinn", files) == {"work/quinn/all-batch-001.md"}


class _StopsAfter(dict):
    """A store whose deletions fail once ``allowed`` of them are done."""

    allowed = 0

    def __delitem__(self, key):
        if self.allowed == 0:
            raise OSError("stopped")
        self.allowed -= 1
        super().__delitem__(key)


@pytest.mark.parametrize("batched", [True, False])
def test_a_removal_stopped_halfway_can_be_repeated(tmp_path, batched):
    full = {}
    source = tmp_path / "corpus.jsonl"
    source.write_text("\n".join(json.dumps(d) for d in fictional_corpus()), encoding="utf-8")
    penlike.new("quinn", me=["quinn@example.org"], files=full)
    penlike.gather("quinn", "jsonl", [str(source)], files=full)
    penlike.build("quinn", files=full)
    if batched:
        penlike.batches("quinn", files=full)
    penlike.use("quinn", files=full)
    n_files = len(penlike.remove("quinn", files=full)["files"])
    assert n_files > 3
    for done in range(1, n_files):
        files = _StopsAfter(full)
        files.allowed = done
        with pytest.raises(OSError, match="stopped"):
            penlike.remove("quinn", yes=True, files=files)
        files.allowed = -1  # no limit
        penlike.remove("quinn", yes=True, files=files)
        assert not _of("quinn", files)
        assert "default_model" not in settings(files=files)


def test_batch_files_without_their_model_can_be_removed(data_dir):
    penlike.batches("quinn", data_dir=str(data_dir))
    (data_dir / "models" / "quinn" / "model.json").unlink()
    penlike.remove("quinn", yes=True, data_dir=str(data_dir))
    assert _of("quinn", _files(data_dir)) == set()
    with pytest.raises(PenlikeError, match="no model named"):
        penlike.remove("quinn", yes=True, data_dir=str(data_dir))


class _Refuses(dict):
    """A store on a disk that refuses to delete some files, in the words of ``dol``."""

    refused = ()

    def __delitem__(self, key):
        if key in self.refused:
            try:
                raise PermissionError(13, "Permission denied", key)
            except PermissionError as error:
                raise KeyError(str(error))
        super().__delitem__(key)


def test_a_refused_deletion_says_which_files_remain():
    files = _Refuses()
    penlike.new("quinn", files=files)
    penlike.note("quinn", "Keeps it short.", files=files)
    note = next(key for key in files if "/notes/" in key)
    files.refused = (note,)
    with pytest.raises(PenlikeError, match="Permission denied") as caught:
        penlike.remove("quinn", yes=True, files=files)
    assert note in str(caught.value) and "penlike remove quinn --yes" in str(caught.value)
    assert _of("quinn", files) == {note, "models/quinn/model.json"}  # the others are gone
    assert [m["name"] for m in penlike.models(files=files)["models"]] == ["quinn"]
    files.refused = ()
    penlike.remove("quinn", yes=True, files=files)
    assert not _of("quinn", files)


@pytest.mark.parametrize("place", ["work/quinn/closed", "models/quinn/notes", "work/quinn"])
def test_a_folder_that_cannot_be_read_is_listed(data_dir, monkeypatch, place):
    closed = data_dir / place
    closed.mkdir(parents=True, exist_ok=True)
    (closed / "all-batch-001.md").write_text("# quinn, batch 1\n")
    scandir = os.scandir

    def refusing(path="."):
        if os.fspath(path).rstrip(os.sep) == str(closed):
            raise PermissionError(13, "Permission denied", str(path))
        return scandir(path)

    monkeypatch.setattr(os, "scandir", refusing)
    planned = penlike.remove("quinn", data_dir=str(data_dir))
    assert f"{closed}{os.sep}" in planned["left"] and str(closed) in planned["summary"]
    if place.startswith("models"):  # the model's own texts would stay behind unseen
        assert "--yes" not in planned["summary"]
        assert (
            "would delete" not in planned["text"]
            and "models/quinn/model.json" not in planned["text"]
        )
        assert planned["text"].count(str(closed)) == 1
        before = set(data_dir.rglob("*"))
        with pytest.raises(PenlikeError, match="Nothing was deleted"):
            penlike.remove("quinn", yes=True, data_dir=str(data_dir))
        assert set(data_dir.rglob("*")) == before


def test_a_hidden_folder_that_cannot_be_read_does_not_stop_a_removal(data_dir, monkeypatch):
    closed = data_dir / "models" / "quinn" / ".snapshots"
    closed.mkdir(parents=True)
    walk = os.walk

    def refusing(top, onerror=None, **options):
        if (data_dir / "models" / "quinn").is_relative_to(top) and onerror:
            onerror(PermissionError(13, "Permission denied", str(closed)))
        return walk(top, onerror=onerror, **options)

    monkeypatch.setattr(os, "walk", refusing)
    done = penlike.remove("quinn", yes=True, data_dir=str(data_dir))
    assert done["left"] == [f"{closed}{os.sep}"]
    assert not _of("quinn", _files(data_dir))


def test_a_folder_the_user_may_not_open_is_listed_and_the_rest_goes(data_dir):
    closed = data_dir / "work" / "quinn"
    closed.mkdir(parents=True, exist_ok=True)
    (closed / "all-batch-001.md").write_text("# quinn, batch 1\n")
    closed.chmod(0)
    try:
        if os.access(closed, os.R_OK):
            pytest.skip("this user may open any folder")
        for _ in range(2):  # the second time nothing else is left of the model
            done = penlike.remove("quinn", yes=True, data_dir=str(data_dir))
            assert done["left"] == [f"{closed}{os.sep}"]
    finally:
        closed.chmod(0o700)
    penlike.remove("quinn", yes=True, data_dir=str(data_dir))
    assert not _of("quinn", _files(data_dir))


def test_the_models_measured_against_it_are_named():
    files = {}
    for name in ("quinn", "house", "other"):
        penlike.new(name, files=files)
        text = "The tide table is on the harbour wall, and the plan is ready for you."
        docs = [{"id": str(n), "text": f"{text} {n}", "words": 15} for n in range(3)]
        penlike.ModelStore(name, files=files).write_docs(docs)
    penlike.build("house", files=files)
    penlike.build("quinn", reference="house", files=files)
    penlike.build("other", files=files)
    planned = penlike.remove("house", files=files)
    assert planned["reference_of"] == ["quinn"] and planned["used_by"] == []
    assert "penlike build <model> --reference ''" in planned["summary"]
    done = penlike.remove("house", yes=True, files=files)
    assert done["reference_of"] == ["quinn"] and "quinn" in done["summary"]
    assert penlike.remove("other", files=files)["reference_of"] == []


def test_a_refused_removal_keeps_the_default_model():
    files = _Refuses()
    penlike.new("quinn", files=files)
    penlike.note("quinn", "Keeps it short.", files=files)
    penlike.use("quinn", files=files)
    files.refused = (next(key for key in files if "/notes/" in key),)
    with pytest.raises(PenlikeError, match="Permission denied"):
        penlike.remove("quinn", yes=True, files=files)
    assert settings(files=files)["default_model"] == "quinn"
    files.refused = ()
    penlike.remove("quinn", yes=True, files=files)
    assert "default_model" not in settings(files=files)


class _NoSettings(dict):
    """A store that cannot write the settings."""

    full = False

    def __setitem__(self, key, value):
        if self.full and "settings" in key:
            raise OSError(28, "No space left on device")
        super().__setitem__(key, value)


@pytest.mark.parametrize("damaged", [False, True])
def test_nothing_is_deleted_while_the_default_cannot_be_changed(damaged):
    files = _NoSettings()
    penlike.new("quinn", files=files)
    penlike.use("quinn", files=files)
    (key,) = [k for k in files if "settings" in k]
    good = files[key]
    if damaged:
        files[key] = "{"
    files.full = not damaged
    before = dict(files)
    with pytest.raises((OSError, ValueError)):
        penlike.remove("quinn", yes=True, files=files)
    assert dict(files) == before
    files.full = False
    files[key] = good
    penlike.remove("quinn", yes=True, files=files)
    assert "default_model" not in settings(files=files)


def test_a_model_that_cannot_be_read_is_named_in_the_dry_run():
    files = {}
    penlike.new("quinn", files=files)
    penlike.new("house", files=files)
    files["models/house/model.json"] = "{"
    planned = penlike.remove("quinn", files=files)
    assert planned["unread"] == ["house"] and planned["reference_of"] == []


def test_a_refusal_is_told_when_the_default_cannot_be_put_back():
    class Store(_NoSettings, _Refuses):
        def __delitem__(self, key):
            self.full = True  # from the first deletion on, no settings can be written
            super().__delitem__(key)

    files = Store()
    penlike.new("quinn", files=files)
    penlike.note("quinn", "Keeps it short.", files=files)
    penlike.use("quinn", files=files)
    files.refused = (next(key for key in files if "/notes/" in key),)
    with pytest.raises(PenlikeError, match="Permission denied"):
        penlike.remove("quinn", yes=True, files=files)
