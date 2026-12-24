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

| [`data_dir`](#penlike.store.data_dir)([data_dir])                          | The data root: the argument, else `$PENLIKE_DATA_DIR`, else the user data folder.   |
|------------------------------------------------------------------------------------------------|-------------------------------------------------------------------------------------|
| [`guide`](#penlike.store.guide)(\*[, data_dir, files])                  | The author-choice guide, `""` when none was ever written.                           |
| [`model_names`](#penlike.store.model_names)(\*[, data_dir, files])            | The names of the models in the store, sorted.                                       |
| [`settings`](#penlike.store.settings)(\*[, data_dir, files])               | The settings, `{}` when none were ever written.                                     |
| [`text_files`](#penlike.store.text_files)(root)                              | A `dol` files store under `root`: `/`-separated keys, UTF-8 text values.            |
| [`write_guide`](#penlike.store.write_guide)(text, \*[, data_dir, files])      | Replace the author-choice guide.                                                    |
| [`write_settings`](#penlike.store.write_settings)(values, \*[, data_dir, files]) | Replace the settings.                                                               |

### Classes

| [`ModelStore`](#penlike.store.ModelStore)(name, \*[, data_dir, files])   | One model's files: documents, registers, profiles and notes.   |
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

Other files in its work folder stay: see [`work_keys()`](#penlike.store.ModelStore.work_keys). When a deletion is
refused the others are still made, and `RemovalStopped` says what is left;
`model.json` goes last and then stays, so that the model is still listed.

* **Return type:**
  [`int`](https://docs.python.org/3/builtins/functions.html#int)

#### require()

Return self, or explain how to make the model when it does not exist.

* **Return type:**
  [`ModelStore`](#penlike.store.ModelStore)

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
