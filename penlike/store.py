"""Where models live, and the one object that reads and writes them.

Everything penlike learns about a writer is private: the documents, the measured
profiles, the notes. None of it belongs in a repository. It lives under the data
root, one folder per kind of data::

    <data root>/
        config/settings.json            the default model
        config/guide.md                 the author-choice guide: which model, when
        models/<name>/model.json        what the model is of, and on what basis
        models/<name>/docs.jsonl        the documents, one per line
        models/<name>/registers.json    the registers and their names
        models/<name>/profiles/<register>.json
        models/<name>/notes/<register>.md
        work/<name>/...                 batch files handed to reader agents

A blend is a model too: its ``model.json`` is the recipe (its sources and their weights),
and it has no other file but the notes on it.

The data root is the ``data_dir`` argument, else ``$PENLIKE_DATA_DIR``, else
``~/.local/share/penlike`` (``$XDG_DATA_HOME`` and ``%LOCALAPPDATA%`` are honoured).

Code reaches files through a ``MutableMapping`` of relative path to text, so the local
folder can be swapped for any other store without touching the rest:

>>> store = ModelStore("ada", files={})
>>> store.write_model({"name": "ada", "kind": "person"})
>>> store.write_docs([{"id": "1", "text": "Hello."}])
>>> store.read_model()["kind"], [d["id"] for d in store.read_docs()]
('person', ['1'])
>>> sorted(store.files)
['models/ada/docs.jsonl', 'models/ada/model.json']
"""

from __future__ import annotations

import json
import os
import re
from collections.abc import Iterable, Iterator, MutableMapping
from pathlib import Path
from typing import Any

from penlike.base import PenlikeError, RemovalStopped, check_name

__all__ = [
    "APP_NAME",
    "DATA_DIR_ENVVAR",
    "ModelStore",
    "data_dir",
    "guide",
    "model_names",
    "settings",
    "text_files",
    "write_guide",
    "write_settings",
]

APP_NAME = "penlike"
DATA_DIR_ENVVAR = "PENLIKE_DATA_DIR"
_SETTINGS_KEY = "config/settings.json"
_GUIDE_KEY = "config/guide.md"
_BATCH_FILE_RE = re.compile(r"[^/]+-batch-\d{3,}\.md")


def data_dir(data_dir: str | os.PathLike | None = None) -> Path:
    """The data root: the argument, else ``$PENLIKE_DATA_DIR``, else the user data folder.

    >>> data_dir("somewhere").is_absolute()
    True
    """
    if data_dir:
        return Path(os.path.abspath(os.path.expanduser(str(data_dir))))
    configured = os.environ.get(DATA_DIR_ENVVAR)
    if configured:
        path = Path(os.path.expanduser(configured))
        if not path.is_absolute():
            raise PenlikeError(f"${DATA_DIR_ENVVAR} must be an absolute path, got {configured!r}")
        return path
    if os.name == "nt":  # pragma: no cover - exercised on Windows CI only
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(base) / APP_NAME
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / APP_NAME


def text_files(root: str | os.PathLike) -> MutableMapping[str, str]:
    """A ``dol`` files store under ``root``: ``/``-separated keys, UTF-8 text values.

    Folders are made on write and never on read, and a delete is permanent.
    """
    from dol import Files, mk_dirs_if_missing, wrap_kvs

    files = mk_dirs_if_missing(Files(str(root), delete_func=os.remove))
    return wrap_kvs(
        files,
        key_decoder=lambda k: k.replace(os.sep, "/"),
        key_encoder=lambda k: k.replace("/", os.sep),
        value_decoder=lambda b: b.decode("utf-8", errors="replace"),
        value_encoder=lambda s: s.encode("utf-8"),
    )


def unreadable_folders(root: Path, *prefixes: str) -> list[str]:
    """The folders under *prefixes* of ``root`` that cannot be listed, as ``/``-separated keys.

    A store shows such a folder as if it were empty.
    """
    refused: list[str] = []

    def refuse(error: OSError) -> None:
        if not isinstance(error, FileNotFoundError):
            refused.append(Path(error.filename).relative_to(root).as_posix() + "/")

    for prefix in prefixes:
        for _ in os.walk(root / prefix, onerror=refuse):
            pass
    return sorted(refused)


def _files(files: MutableMapping[str, str] | None, root: Any) -> MutableMapping[str, str]:
    return text_files(data_dir(root)) if files is None else files


def _file_name(register: str) -> str:
    """A register's file name: a valid name, or one of the store's own (``_all``, ``general``)."""
    return register if register in ("_all", "general") else check_name(register)


def settings(
    *, data_dir: Any = None, files: MutableMapping[str, str] | None = None
) -> dict[str, Any]:
    """The settings, ``{}`` when none were ever written."""
    files = _files(files, data_dir)
    return json.loads(files[_SETTINGS_KEY]) if _SETTINGS_KEY in files else {}


def write_settings(
    values: dict[str, Any],
    *,
    data_dir: Any = None,
    files: MutableMapping[str, str] | None = None,
) -> None:
    """Replace the settings."""
    _files(files, data_dir)[_SETTINGS_KEY] = json.dumps(values, indent=2) + "\n"


def guide(*, data_dir: Any = None, files: MutableMapping[str, str] | None = None) -> str:
    """The author-choice guide, ``""`` when none was ever written.

    The guide says which model to write with in which situation. It is prose, kept
    by the person or by an agent on their behalf, and read before a model is chosen.
    """
    files = _files(files, data_dir)
    return files[_GUIDE_KEY] if _GUIDE_KEY in files else ""


def write_guide(
    text: str, *, data_dir: Any = None, files: MutableMapping[str, str] | None = None
) -> None:
    """Replace the author-choice guide."""
    _files(files, data_dir)[_GUIDE_KEY] = text if text.endswith("\n") else text + "\n"


def model_names(
    *, data_dir: Any = None, files: MutableMapping[str, str] | None = None
) -> list[str]:
    """The names of the models in the store, sorted."""
    files = _files(files, data_dir)
    found = {
        key.split("/")[1]
        for key in files
        if key.startswith("models/") and key.endswith("/model.json")
    }
    return sorted(found)


class ModelStore:
    """One model's files: documents, registers, profiles and notes.

    ``files`` is the seam. The default is a local folder; any ``MutableMapping`` of
    relative path to text works, which is how tests run without touching a disk.
    """

    def __init__(
        self,
        name: str,
        *,
        data_dir: str | os.PathLike | None = None,
        files: MutableMapping[str, str] | None = None,
    ):
        self.name = check_name(name)
        self.files = _files(files, data_dir)
        self.prefix = f"models/{name}/"
        self.work_prefix = f"work/{name}/"

    def _key(self, *parts: str) -> str:
        return self.prefix + "/".join(parts)

    def exists(self) -> bool:
        return self._key("model.json") in self.files

    def require(self) -> ModelStore:
        """Return self, or explain how to make the model when it does not exist."""
        if not self.exists():
            known = model_names(files=self.files)
            listing = ", ".join(known) if known else "none yet"
            raise PenlikeError(
                f"there is no model named {self.name!r} (models: {listing}). "
                f"Make it with: penlike new {self.name}"
            )
        return self

    # -- JSON records ------------------------------------------------------------
    def _read_json(self, key: str, default: Any) -> Any:
        return json.loads(self.files[key]) if key in self.files else default

    def _write_json(self, key: str, value: Any) -> None:
        self.files[key] = json.dumps(value, indent=2, ensure_ascii=False) + "\n"

    def read_model(self) -> dict[str, Any]:
        return self._read_json(self._key("model.json"), {})

    def write_model(self, model: dict[str, Any]) -> None:
        self._write_json(self._key("model.json"), model)

    def read_registers(self) -> dict[str, dict[str, Any]]:
        return self._read_json(self._key("registers.json"), {})

    def write_registers(self, registers: dict[str, dict[str, Any]]) -> None:
        self._write_json(self._key("registers.json"), registers)

    def read_profile(self, register: str) -> dict[str, Any] | None:
        return self._read_json(self._key("profiles", f"{_file_name(register)}.json"), None)

    def write_profile(self, register: str, profile: dict[str, Any]) -> None:
        self._write_json(self._key("profiles", f"{_file_name(register)}.json"), profile)

    def clear_profiles(self) -> None:
        for key in [k for k in self.files if k.startswith(self._key("profiles") + "/")]:
            del self.files[key]

    # -- documents ---------------------------------------------------------------
    def read_docs(self) -> list[dict[str, Any]]:
        key = self._key("docs.jsonl")
        if key not in self.files:
            return []
        return [json.loads(line) for line in self.files[key].splitlines() if line.strip()]

    def write_docs(self, docs: Iterable[dict[str, Any]]) -> None:
        lines = [json.dumps(doc, ensure_ascii=False) for doc in docs]
        self.files[self._key("docs.jsonl")] = "\n".join(lines) + ("\n" if lines else "")

    # -- notes -------------------------------------------------------------------
    def read_notes(self, register: str) -> str:
        key = self._key("notes", f"{_file_name(register)}.md")
        return self.files[key] if key in self.files else ""

    def write_notes(self, register: str, text: str) -> None:
        self.files[self._key("notes", f"{_file_name(register)}.md")] = text

    def note_registers(self) -> list[str]:
        prefix = self._key("notes") + "/"
        return sorted(k[len(prefix) : -3] for k in self.files if k.startswith(prefix))

    # -- whole model -------------------------------------------------------------
    def keys(self) -> Iterator[str]:
        return (k for k in list(self.files) if k.startswith(self.prefix))

    def work_keys(self) -> tuple[list[str], list[str]]:
        """The files of the model's work folder: its batch files, and any other file.

        A batch file is told by its name and its first line; a file someone else put
        there, even one named like a batch, is among the others, and so is one that
        cannot be read. Hidden files, which the store does not list, are in neither.
        """
        first_line = re.compile(re.escape(self.batch_title()) + r"\d+\r?\n")
        batch_files, others = [], []
        for key in [k for k in self.files if k.startswith(self.work_prefix)]:
            named_so = _BATCH_FILE_RE.fullmatch(key.removeprefix(self.work_prefix))
            try:
                is_batch = named_so and first_line.match(self.files[key])
            except KeyError:  # what the store raises for a file it cannot read
                is_batch = False
            (batch_files if is_batch else others).append(key)
        return batch_files, others

    def batch_title(self, number: int | str = "") -> str:
        """The first line of the model's batch file ``number`` (how it starts, without one)."""
        return f"# {self.name}, batch {number}"

    def delete(self) -> int:
        """Delete every file of the model, its batch files included, and return how many.

        Other files in its work folder stay: see :meth:`work_keys`. When a deletion is
        refused the others are still made, and :class:`RemovalStopped` says what is left;
        ``model.json`` goes last and then stays, so that the model is still listed.
        """
        batch_files, _ = self.work_keys()
        last = self._key("model.json")
        keys = sorted([*self.keys(), *batch_files], key=lambda key: key == last)
        refused: dict[str, Exception] = {}
        for key in keys:
            if key == last and refused:
                break
            try:
                del self.files[key]
            except (OSError, KeyError) as error:  # dol raises KeyError for a refused deletion
                refused[key] = error
        if refused:
            first = next(iter(refused.values()))
            cause = first.__cause__ or first.__context__ or first
            listed = ", and the model stays listed" if last in keys else ""
            raise RemovalStopped(
                f"{len(refused)} of the {len(keys)} files of {self.name!r} could not be deleted "
                f"({cause}): {', '.join(refused)}. Its other texts are gone{listed}. "
                f"When the files can be deleted, repeat: penlike remove {self.name} --yes"
            ) from first
        return len(keys)
