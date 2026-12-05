# Table

`Table` lines up rows made of parts. `ProgressBar` and `Logger` are rows of a table; you can also build your own.

```python
from modern import Table, TableRow, TextPart

table = Table([
    TableRow([TextPart("a"), TextPart("x")]),
    TableRow([TextPart("long"), TextPart("y")]),
])
print("\n".join(table.render(80)))
# a    x
# long y
```

## Parts

A part is a subclass of `TablePart` that implements `render(row, width)` and returns the text of its cell. The text may contain colors (ANSI escape sequences) and newlines.

- **Columns.** The parts of all rows that share a column are drawn at the same position and padded to the widest of them. By default, parts of the same type share a column; override `column()` to choose another key. When a row has two parts with the same key, the second one is in a column of its own.
- **Order.** Columns keep the order of the parts in each row; where two rows disagree (`[A, B]` and `[B, A]`), the earlier row wins. A row that lacks a column leaves a blank cell there.
- **Alignment.** Set `align` to `Alignment.LEFT` (default), `Alignment.RIGHT` or `Alignment.CENTER`.
- **Flexible parts.** A part with `flexible = True` takes the width the other columns leave (several flexible columns share it equally). It receives that width as `width`; other parts receive `None`. `BarPart` (the bar of a progress bar) and the logger's `MessagePart` are flexible. In a column where some rows have a flexible part and others a fixed one, the column is as wide as the fixed cells, and the flexible parts get that width.
- **Hidden columns.** A column whose text is empty (apart from colors) in every row is not drawn at all. Spaces count as text. Columns with a flexible part are always drawn.
- **Line ends.** Cells after the last non-empty cell of a line are left out, so lines carry no trailing padding.
- **Several lines.** When a cell has several lines, the following lines start in the same column, and the other columns are blank on them.

Widths are measured in terminal columns (`Text.measure`): escape sequences take no space, and wide characters (such as CJK) take two. Tabs are not supported.

`render` must not write to the terminal (no `print` or logging): it runs while the table is locked, and writing would wait for the terminal, which may be waiting for the table.

## Live tables

A `Table` is a `TerminalRegion`, so it can be shown in the live area of a `Terminal` (see [terminal.md](terminal.md)):

```python
from modern import Terminal

terminal = Terminal.default()
terminal.attach(table)   # shown at the bottom, redrawn in place
terminal.refresh()       # after changing a row
terminal.freeze(table)   # leave its last state in the output
```

To render a single row with the column widths of the whole table, use `table.layout(width).render(row)`.
