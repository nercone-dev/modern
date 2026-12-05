# ProgressBar

```python
from modern import ProgressBar

bar = ProgressBar("Download", total=100)
for _ in range(100):
    bar.update(1)
bar.finish()
```

A progress bar is a row of a [table](table.md) made of parts. The bars of one table are shown together in the live area of a [terminal](terminal.md); when every bar of the table has finished, they are left in the output as they are and the table empties, ready for the next bars.

Options of `ProgressBar(name, total, *, current=0, start=True, parts=None, primary_color="blue", secondary_color="grey", table=None, terminal=None)`:

- `start`: show the bar right away. Otherwise, call `start()`.
- `parts`: the parts of the bar, in order. The default is `[BarPart(), NamePart(), PercentagePart(), ProgressPart(), MessagePart()]`.
- `table`: the table the bar belongs to. By default, the bars of one terminal share `ProgressBar.default_table(terminal)`.
- `terminal`: the terminal to draw on. By default, `Terminal.default()`.

Methods: `update(amount=1)`, `set_message(message)`, `finish()`.

## Parts

| Part | Shows |
| --- | --- |
| `BarPart(length=None, primary="━", secondary="━")` | The bar. Without `length`, it fills the width the other parts leave. |
| `NamePart()` | The name, in the primary color. |
| `PercentagePart()` | The percentage, or `DONE`. |
| `ProgressPart()` | `(current/total)`, hidden once done. |
| `SpeedPart(backend=None, unit="it")` | The rate, such as `12.50it/s`. |
| `ETAPart(backend=None)` | The time left. |
| `MessagePart()` | The message set with `set_message`. |
| `TextPart(text, color="default")` | A fixed text. |

The bar is a part like the others, so it can go anywhere in the row:

```python
ProgressBar("Build", 10, parts=[NamePart(), BarPart(length=20), PercentagePart()])
```

To make a part, subclass `ProgressBarPart` and implement `render(bar, width)` (see [table.md](table.md)). `on_update(bar)` is called each time the bar moves.
