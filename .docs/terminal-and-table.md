# Terminal and Table: design notes

This records how the live area of `Terminal` and the column layout of `Table` work, and why. User-facing behavior is in `docs/terminal.md` and `docs/table.md`.

## Terminal

### State lives in an instance

`Terminal` used to be a class of static methods over module globals (the regions, their heights, the stdout proxy, the render thread). Nothing owned that state, it could not be tested without touching `sys.stdout`, and only one output stream was possible. Now each `Terminal` owns its state, and `Terminal.default()` is the shared one on standard output. `Logger` and `ProgressBar` take a `terminal` argument; tests pass a `Terminal` with a fixed size on a fake stream.

### Drawing

- The live area is redrawn whole: move the cursor to the top of the area (`CSI n A`), clear to the end of the screen (`CSI J`), write every line. Everything goes out in one `write` and one `flush`, so the terminal gets it as a single update.
  - The old code also redrew a single region in place when its height had not changed. That saved little (the throttle already bounds redraws) and was a second code path to get right, so it was dropped.
  - Overwriting each line with `CSI K` instead of clearing was considered to reduce flicker, but `CSI K` written after a line exactly as wide as the terminal clears its last character on xterm-like terminals (the cursor sits in the "pending wrap" state on the last column), and it does not clear the second row of a wrapped line.
- `Terminal.rows` is the number of *screen rows* the area takes, counting wrapped lines (`Text.measure`, which ignores escape sequences and counts wide characters as two columns). The old code counted lines, so a line wider than the terminal left a stale row behind on every redraw.
- The cursor cannot move above the top of the screen, so an area taller than the screen could never be erased. `paint` keeps only the bottom `height - 1` rows of it. The bottom is kept because that is where a prompt is.
- `Terminal.cursor_row` is the row of the area the cursor is on. A region can ask for the cursor with `cursor()` (the logger prompt does, so the cursor is where the user types); erasing starts by moving up `cursor_row` rows, not the height of the area.

### Writing above the area

A line written without its newline before the first region is attached has already been sent, so it cannot be held back; `attach` starts the area on a new line instead (`line_start` tracks this), or erasing the area would erase that line.

`write` erases the area, writes the text, and redraws the area. A partial line (no newline yet) is held in `pending` while regions are attached: drawing the area after it would put the area on the same row as the line. When the last region is removed, the held text is written.

`print()` is routed through `write` by replacing `sys.stdout` with a `TerminalProxy`, only while regions are attached and only when `sys.stdout` is the terminal's stream. `sys.stderr` is not captured.

### Throttling

If a redraw raises in the painter thread (a broken part, a closed pipe), the thread clears `painter` before it ends, so the next `refresh()` starts a new one; otherwise every later refresh would wake a thread that no longer exists. If painting raises in `attach`, the region is taken off again.

`refresh()` marks the area dirty and wakes a painter thread, which sleeps `interval` seconds and then redraws once for all requests made meanwhile. The thread ends when the area becomes empty and is started again by the next `refresh()`; the old thread never ended. `redraw()` draws at once, for changes that must be visible immediately (a finished bar, a typed key).

A region can animate on its own time, without being refreshed: `TerminalRegion.animated` (False by default, True for a table with an indeterminate progress bar). While any attached region is animated, the painter waits an `interval` timeout instead of waiting for a wake, and redraws on the timeout too; when it is woken by a `refresh` it keeps the throttle sleep as before. `attach` refreshes once for an animated region, so a bar that starts while the painter is waiting does not leave it asleep. When no region is animated the loop goes back to waiting for wakes, and an area with none costs nothing.

`close()` is registered with `atexit` while regions are attached, so that held text is not lost and `sys.stdout` is given back if the program ends without finishing its bars.

### Size

`shutil.get_terminal_size()` reads the size of `sys.__stdout__`, which is wrong for a `Terminal` on another stream, and before Python 3.11 it passes through a size of 0x0 (some ptys and CI terminals), which made every character count as a row. `size()` reads `COLUMNS`/`LINES`, then the stream's own terminal, and uses 80x24 for anything missing or zero.

### Measuring

`Text.measure` strips CSI, OSC (hyperlinks, titles) and other escape sequences itself; `strip_ansi` leaves OSC 8 hyperlinks in. Counting too wide is the dangerous direction: a line counted as two rows that takes one makes each erasure move one row too high and eat a line of earlier output on every redraw.

### Not a terminal

When the stream is not a TTY, in-place drawing would fill files and pipes with escape sequences and with one copy of each bar per update. Regions are then written once, when frozen; `refresh`/`redraw` do nothing.

### Locks

There are two kinds of locks: `Terminal.lock` and `Table.lock`. Painting takes the terminal lock and then, inside `render`, the table lock. Code must never take a terminal lock while holding a table lock, or a painter thread and a caller can deadlock. That is why `ProgressBar.finish` takes `terminal.lock` before checking the bars of the table, and why `Logger.log` renders its line (table lock) before writing it (terminal lock). `ProgressBar.update` takes only the table lock, so that the painter does not render ETA backends while they change. A part's `render` that prints or logs breaks the rule; docs/table.md forbids it.

### Prompt input

`TerminalInput` applies its mode with `TCSANOW`, not `TCSAFLUSH`, so keys typed before the prompt appears are kept. It turns off echo, canonical mode, signals (so Ctrl+C arrives as `\x03` and `interrupt_ignore` can work) and input translation, but leaves output processing on. The old code used `tty.setraw`, which also turns off output processing; then a `\n` written by another thread (a progress bar redraw) does not return to column 0. `tty.cfmakeraw` cannot be used either: it exists only from Python 3.12.

The prompt is a region (`LoggerPrompt`) instead of writing to the stream directly, so that it works while progress bars are live.

## Table

`Logger.format` and `ProgressBar.render` each had a copy of the same column alignment (one column per part type, merged in part order across all instances, empty columns dropped). The progress bar's bar was not a part: it was drawn between `prefix` and `suffix` with the remaining width. `Table`, `TableRow` and `TablePart` take that mechanism out of both, and the bar becomes `BarPart`, a *flexible* part.

Decisions:

- **Columns are keyed by `column()`, then by occurrence.** The type of the part is the default key, as before. The occurrence index fixes a bug: two `TextPart`s in one row used to collide in one column and one of them was lost.
- **A single `render(row, width)` for every part.** Flexible parts get the column width; fixed parts get `None`, because their width is what is being measured. A separate method for flexible parts was considered, but then a part's kind would depend on which method it implements; with one method and a `flexible` flag, `BarPart(length=10)` can switch to fixed per instance.
- **Fixed cells are rendered once per layout.** `Table.layout(width)` renders the fixed parts of every row (they are needed for the column widths) and `TableLayout.render(row)` reuses them; flexible parts are rendered only for the rows being drawn. A live table renders all its rows from one layout, so a redraw costs one pass over the parts instead of one per row as before.
- **Alignment belongs to the column.** `SpeedPart` and `ETAPart` used to right-align themselves by measuring every other bar through a global list; now they set `align = Alignment.RIGHT`. `ProgressPart` still looks at the other bars of its table, because it aligns the numbers *inside* its text.
- **No trailing padding.** Cells after the last non-empty cell of a line are left out, and the last cell is not padded. This keeps the old logger behavior (no padding without a suffix) and keeps log files free of trailing spaces.
- **Multi-line cells.** The logger used to indent the lines after the first by hand. A cell may now span lines; the following lines start in the same column and the other columns are blank. That indentation is what the logger did.
- **Mixed columns.** Whether a column stretches is decided per column, not by its first part: only a column made of flexible parts alone stretches. A column that also has fixed cells is as wide as them, so a `BarPart()` and a `BarPart(length=30)` in one table cannot make a line wider than the terminal.
- **Membership is explicit.** Rows join a table with `add` and leave with `remove`/`clear`. The old global `progress_bars` list kept every bar ever made, so it grew forever and finished bars kept affecting the width of new ones. Bars now leave their table when it is frozen. The default table is one per terminal (`ProgressBar.default_table(terminal)`): a table is attached to one terminal, and a shared one would stay attached to the others when frozen on one. Loggers stay in their table, as they did in the global list.
- **Names.** `TableRow` and `TablePart` (not `Row` and `Part`) match the existing `LoggerPart`/`ProgressBarPart` and do not take short generic names in the package namespace.

`Logger` renders a line by setting its `level` and `message` and laying out the whole table under the table lock, so that the parts of other loggers (which read their own state) give the widths of the columns.
