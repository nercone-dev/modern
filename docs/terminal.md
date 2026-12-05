# Terminal

`Terminal` writes to a stream (standard output by default) and keeps a *live area* at the bottom: regions attached to it stay below everything else that is written and are redrawn in place. Progress bars and logger prompts use it.

```python
from modern import Terminal

terminal = Terminal.default()       # the one Logger and ProgressBar use by default
terminal = Terminal(sys.stderr)     # or one on another stream
```

Options of `Terminal(stream, *, interactive=None, size=None, interval=0.03)`:

- `interactive`: whether to draw in place. By default, it is whether the stream is a terminal (`isatty()`).
- `size`: a fixed `os.terminal_size`. By default, the size is read each time the area is drawn: `COLUMNS` and `LINES` when set, then the size of the stream's terminal, then 80x24.
- `interval`: the shortest time between two redraws requested with `refresh()`, in seconds.

## Regions

A region is a subclass of `TerminalRegion` with `render(width) -> List[str]`, which returns its lines for a terminal `width` columns wide. Lines must not contain newlines; a line wider than the terminal wraps. A region can also implement `cursor()`, returning where the cursor should rest after it is drawn, as `(line, column)`.

- `attach(region)`: show region at the bottom of the live area.
- `refresh()`: redraw soon. Calls within `interval` seconds share one redraw, made by a background thread that ends when the live area is empty. Use it for frequent updates.
- `redraw()`: redraw now.
- `freeze(region)`: remove region and leave its last rendering in the output.
- `detach(region)`: remove region and erase it.

When the live area is taller than the screen, only its bottom part is shown.

## Writing

`write(text)` writes text above the live area. While regions are attached, `print()` to standard output goes through it too, and a line is held back until its newline arrives (so that the live area is not drawn in the middle of it). When the last region is removed, standard output is put back and any held text is written.

Only output that goes through the terminal is placed above the live area. Output written another way while regions are attached (standard error, `sys.stdout.buffer`, `input()`, subprocesses, a `logging` handler bound to standard error) moves the cursor without the terminal knowing, and the next redraw can leave stale lines or erase lines above. Standard output is only routed through the terminal while regions are attached, so a `print(..., end="")` made before the first region appears is not known either, and the live area starts on that line; write such text with `terminal.write` instead, or end it with a newline.

At exit, or when `close()` is called, the live area is left as it is, held text is written and standard output is put back.

## When the output is not a terminal

When the stream is a file or a pipe, nothing is drawn in place, so no escape sequences end up in it: `write` writes as is, `refresh` and `redraw` do nothing, and a region is written once when it is frozen. A progress bar, for example, appears once in its finished state.

## Reading keys

`TerminalInput` reads characters one at a time from standard input without echo or line editing. Use it as a context manager. Ctrl+C arrives as `"\x03"` instead of raising `KeyboardInterrupt`; `read()` returns `""` at the end of input. Keys typed before the context is entered are kept.
