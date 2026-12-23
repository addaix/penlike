# penlike.blending

Blends: a recipe that names several models and how much of each to use.

A blend is a model of kind `blend`. It is saved as its recipe only: the names of its
sources, a weight for each, and optionally the register to take from a source. It holds
no text, no figure and no copy of a source’s notes. Everything else is worked out from
the sources each time the blend is used, so a source that is rebuilt changes the blend,
and one that is removed stops it with an error.

What code does and what is left to the reader of the brief:

- figures (lengths, rates, shares of texts) are averaged by weight, in
  [`penlike.profile.blend_profiles()`](penlike.profile.html.md#penlike.profile.blend_profiles);
- where the average describes no source, code finds it and says so
  ([`conflict_lines()`](#penlike.blending.conflict_lines));
- notes are prose and are never merged. They are shown whole under their source’s name,
  heaviest source first, and whoever writes settles a contradiction by that order.

```pycon
>>> recipe = [parse_source("ada=3"), parse_source("grace:document")]
>>> [(source_name(s), share) for s, share in zip(recipe, shares(recipe))]
[('ada', 0.75), ('grace:document', 0.25)]
```

### Module Attributes

| [`BLEND`](#penlike.blending.BLEND)   | The kind of a model that is a recipe over other models.   |
|----------------------------------------------------------|-----------------------------------------------------------|

### Functions

| [`conflict_lines`](#penlike.blending.conflict_lines)(profile)   | Where the sources of a blended profile are too far apart for their average to mean anything.                            |
|----------------------------------------------------------------------------|-------------------------------------------------------------------------------------------------------------------------|
| [`describe_recipe`](#penlike.blending.describe_recipe)(sources)  | A recipe in one line.                                                                                                   |
| [`parse_source`](#penlike.blending.parse_source)(spec)        | Read one source of a blend, written `model`, `model=2` or `model:register=2`.                                           |
| [`read_style`](#penlike.blending.read_style)(style, models) | Read what [`write_style()`](#penlike.blending.write_style) wrote, or `None` when `style` is a plain name. |
| [`shares`](#penlike.blending.shares)(sources)           | The weights as parts of one, whatever they sum to.                                                                      |
| [`source_name`](#penlike.blending.source_name)(source)       | A source as it is written in a recipe, without its weight.                                                              |
| [`split_count`](#penlike.blending.split_count)(n, parts)     | Divide `n` examples by weight, with one for every source when there are enough.                                         |
| [`uncounted_lines`](#penlike.blending.uncounted_lines)(profile)  | Which sources of a blended profile have too few texts to be averaged or checked against.                                |
| [`write_style`](#penlike.blending.write_style)(chosen)       | The `style` that names one register for each source of a blend.                                                         |

### penlike.blending.BLEND *= 'blend'*

The kind of a model that is a recipe over other models.

### penlike.blending.conflict_lines(profile)

Where the sources of a blended profile are too far apart for their average to mean anything.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.blending.describe_recipe(sources)

A recipe in one line.

```pycon
>>> describe_recipe([parse_source("ada=2"), parse_source("grace=2")])
'50% ada, 50% grace'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.blending.parse_source(spec)

Read one source of a blend, written `model`, `model=2` or `model:register=2`.

A weight counts relative to the others; without one it is 1.

```pycon
>>> parse_source("ada:email.one=0.5")
{'model': 'ada', 'register': 'email.one', 'weight': 0.5}
>>> parse_source("ada=0")
Traceback (most recent call last):
    ...
penlike.base.PenlikeError: the weight in 'ada=0' must be a number above zero
```

* **Return type:**
  [`dict`](https://docs.python.org/3/builtins/stdtypes.html#dict)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`Any`](https://docs.python.org/3/library/typing.html#typing.Any)]

### penlike.blending.read_style(style, models)

Read what [`write_style()`](#penlike.blending.write_style) wrote, or `None` when `style` is a plain name.

```pycon
>>> read_style("ada:email.one+grace:document", ["ada", "grace"])
[('ada', 'email.one'), ('grace', 'document')]
>>> read_style("email.one", ["ada", "grace"]) is None
True
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`tuple`](https://docs.python.org/3/builtins/stdtypes.html#tuple)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str), [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]] | [`None`](https://docs.python.org/3/builtins/constants.html#None)

### penlike.blending.shares(sources)

The weights as parts of one, whatever they sum to. Never rounded: rounding is for display.

```pycon
>>> shares([parse_source("ada=1e308"), parse_source("grace=1e308")])
Traceback (most recent call last):
    ...
penlike.base.PenlikeError: the weights are too large, or too far apart, to add up; use ...
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`float`](https://docs.python.org/3/builtins/functions.html#float)]

### penlike.blending.source_name(source)

A source as it is written in a recipe, without its weight.

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)

### penlike.blending.split_count(n, parts)

Divide `n` examples by weight, with one for every source when there are enough.

```pycon
>>> split_count(5, [0.5, 0.5]), split_count(5, [0.95, 0.05]), split_count(1, [0.4, 0.6])
([3, 2], [4, 1], [0, 1])
```

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`int`](https://docs.python.org/3/builtins/functions.html#int)]

### penlike.blending.uncounted_lines(profile)

Which sources of a blended profile have too few texts to be averaged or checked against.

* **Return type:**
  [`list`](https://docs.python.org/3/builtins/stdtypes.html#list)[[`str`](https://docs.python.org/3/builtins/stdtypes.html#str)]

### penlike.blending.write_style(chosen)

The `style` that names one register for each source of a blend.

```pycon
>>> write_style([("ada", "email.one"), ("grace", "document")])
'ada:email.one+grace:document'
```

* **Return type:**
  [`str`](https://docs.python.org/3/builtins/stdtypes.html#str)
