# Module structure: design notes

This records how the packages are laid out and why. User-facing behavior is in `docs/`.

## Package layout

Each feature package has the same shape:

- `main.py` holds the feature's main class and its part base class (`Logger`/`LoggerPart`, `ProgressBar`/`ProgressBarPart`).
- `parts.py` holds the built-in parts.
- `__init__.py` re-exports the public names; the names in `__all__` are the public API.

`progressbar` has one more module, `eta.py`, holding the rate estimation mechanism (see below).

## The circular import between main.py and parts.py

`main.py` needs the built-in parts (they are the default parts of a new `Logger`/`ProgressBar`) and `parts.py` needs the base class (its parts subclass it). Whichever module is imported first, the other is only half-initialized when it is imported back.

The convention that works, used by both packages:

- The base class (`LoggerPart`, `ProgressBarPart`) is defined early in `main.py`, before anything imports `parts.py`.
- `main.py` imports `parts.py` *after* the base class definition, in the middle of the file.
- `parts.py` imports `main` as a module (`from . import main`) and reaches into it (`main.LoggerPart`) only where needed.

Because `parts.py` evaluates `main.XPart` in its class headers at import time, the import in `main.py` cannot move to the top of the file. Moving the base classes into `parts.py` was considered to break the cycle: then `main.py` could import `parts.py` at the top. It was rejected because the base classes belong with the main class (they are its extension point, typed against it), and because both packages already share this convention; a special case for one package would cost more clarity than the cycle costs.

`eta.py` has no such constraint: it depends on nothing in the package, so it is imported normally at the top of `parts.py` and of `__init__.py`.

## The ETA mechanism is its own module

The rate estimation mechanism (backends such as `EnsembleETABackend` and `AutoETABackend`, `RateSample`, `ETAPrediction`) used to live in `progressbar/parts.py` together with the UI parts. It was split into `progressbar/eta.py` because:

- The two halves change for unrelated reasons. A backend's math and a part's rendering were edited together in one file, and a reader of one had to wade through the other.
- The backends are usable without the UI: `ETAPart`/`SpeedPart` take a `backend` argument, and anything that can call `update(time, current)` can host an estimator. A module with no dependency on the rest of the package states that.
- The mechanism is most of the file (about 380 of 444 lines).

The split moved the code verbatim (docstrings added); `__init__.py` re-exports the backend names so the public API (`from modern.progressbar import AutoETABackend`) is unchanged. `RateSample` and `ETAPrediction` stay out of `__all__`, as before: they are arguments and results of the mechanism, not names users are meant to import, but they remain importable from `modern.progressbar.eta`.

## Color names

`Color.from_name` maps names to SGR codes with two dicts, `FOREGROUND_CODES` and `BACKGROUND_CODES`, instead of an if/elif chain per mode. The mapping was checked name by name against the old chain, including these quirks, which are kept because they are observable behavior:

- The foreground white family is `white`, `bright_gray`, `light_gray`; the background family also accepts `bright_grey` and `light_grey`. The asymmetry looks unintended, but dropping or adding an alias would change which names work.
- An unknown name gives `Color()` (the default foreground, 39) in both modes; `from_name` does not pass its `background` argument to the fallback.
- `reset`, `default`, `bold` and `underline` are not part of the dicts: they are checked first, and `default` depends on the mode.

## Logger prompt input

`Logger.ask` reads keys with `Logger.read_key`, which consumes the bytes that are not text and returns `None` for them: escape sequences (CSI `ESC [ ... final` and SS3 `ESC O key`, as sent by arrow and function keys, POSIX only) and, on Windows, the `\x00`/`\xe0` prefix of a special key. The editing loop then only dispatches on characters. Other control characters (any `\x00`–`\x1f` not handled above) fall through the dispatch and are ignored, as before.
