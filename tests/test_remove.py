"""Removing a model takes its texts everywhere penlike put them, on an invented author."""

import json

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
