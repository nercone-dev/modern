# ProgressBar

```python
from modern import ProgressBar

bar = ProgressBar("Download", total=100)
for _ in range(100):
    bar.update(1)
bar.finish()
```

A progress bar is a row of a [table](table.md) made of parts. The bars of one table are shown together in the live area of a [terminal](terminal.md); when every bar of the table has finished, they are left in the output as they are and the table empties, ready for the next bars.

Options of `ProgressBar(name, total=None, *, current=0, start=True, parts=None, primary_color="blue", secondary_color="grey", table=None, terminal=None)`:

- `total`: the number of items the bar will go through. Without it, the bar is indeterminate (see below).
- `start`: show the bar right away. Otherwise, call `start()`.
- `parts`: the parts of the bar, in order. The default is `[BarPart(), NamePart(), PercentagePart(), ProgressPart(), MessagePart()]`.
- `table`: the table the bar belongs to. By default, the bars of one terminal share `ProgressBar.default_table(terminal)`.
- `terminal`: the terminal to draw on. By default, `Terminal.default()`.

Methods: `update(amount=1)`, `set_message(message)`, `finish()`.

## Indeterminate

A bar without a `total` does not know how much is left, so instead of a percentage it sweeps a segment across the track until it finishes:

```python
bar = ProgressBar("Scan")
for item in items:
    bar.update(1)  # counts the items done; the count is not shown
bar.finish()
```

The sweep repeats once every 1.5 seconds. `BarPart.sweep_width` (the segment, as a fraction of the track, 0.4 by default) and `BarPart.sweep_period` (one crossing in seconds) can be changed to taste.

While the bar runs, the parts that need a total show nothing: the percentage, the count and the ETA. `SpeedPart`, `NamePart` and `MessagePart` work as usual. When the bar finishes, the sweep stops and the bar shows full and `DONE`, like any finished bar.

## Parts

| Part | Shows |
| --- | --- |
| `BarPart(length=None, primary="━", secondary="─")` | The bar: `primary` draws the filled part, `secondary` the unfilled. Without `length`, it fills the width the other parts leave. An indeterminate bar sweeps a segment across it. |
| `NamePart()` | The name, in the primary color. |
| `PercentagePart()` | The percentage, or `DONE`. Nothing on an indeterminate bar while it runs. |
| `ProgressPart()` | `(current/total)`, hidden once done, and never on an indeterminate bar. |
| `SpeedPart(backend=None, unit="it")` | The rate, such as `12.50it/s`. |
| `ETAPart(backend=None)` | The time left, never on an indeterminate bar. |
| `MessagePart()` | The message set with `set_message`. |
| `TextPart(text, color="default")` | A fixed text. |

The bar is a part like the others, so it can go anywhere in the row:

```python
ProgressBar("Build", 10, parts=[NamePart(), BarPart(length=20), PercentagePart()])
```

To make a part, subclass `ProgressBarPart` and implement `render(bar, width)` (see [table.md](table.md)). `on_update(bar)` is called each time the bar moves.
