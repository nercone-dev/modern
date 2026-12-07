# ProgressBar: design notes

This records how the indeterminate mode of `ProgressBar` works and why. User-facing behavior is in `docs/progressbar.md`.

## Indeterminate mode

A bar without a `total` is indeterminate: it does not know how much is left, so it cannot show a fraction. It shows an animation instead, until `finish()` is called.

### The trigger is `total=None`

The alternative was a separate flag (`indeterminate=True`) or a separate class. Both were rejected: the total is exactly what the bar cannot know, so its absence is the natural trigger, and one class keeps `update`, `finish` and the parts shared between the two modes. The default of `total` changed from required to `None` for this; every place that divided by or compared against the total now guards `total is None` first.

### The animation copies the website

The website project's progress bar animates its indeterminate state (in `progress.css`) as a segment 40% of the track wide, crossing the track once per 1.5s with the easing `cubic-bezier(0.65, 0, 0.35, 1)`, forever. `BarPart.sweep` reproduces that in characters:

- The segment's left edge moves from `-0.4 * L` to `+L` (in units of the track length `L`), which is the CSS `translateX(-100%)` to `translateX(250%)` of a 40%-wide element.
- The easing is easeInOutCubic, which approximates that bezier closely enough for a character grid. `BarPart.ease` is that function; it is symmetric around 0.5, so the crossing decelerates into and accelerates out of the edges like the website's.
- The phase comes from `time.monotonic()` modulo `sweep_period`, with the start stamped on the first render (`sweep_start`). Stamping at first render matches the website, where the animation starts when the element appears, not when the bar object was made.
- A cell is inside the segment when its center is between the edges (`left <= i + 0.5 < left + width`), so cells enter and leave the segment as it moves, and a segment narrower than a cell still shows when it covers the cell's center.
- `sweep_width` and `sweep_period` are class attributes of `BarPart`, so they can be tuned without subclassing.

### The glyphs and colors of the track and the segment

A determinate bar draws the filled part in `primary` and `primary_color`, and the unfilled part in `secondary` and `secondary_color`. The two defaults were both `"━"` at first, so the parts differed in color alone; the default `secondary` is now `"─"`, so they differ in glyph as well. The sweep uses the same two signals: the segment is drawn in `primary` and `primary_color`, the track in `secondary` and `secondary_color`, and the line ends with `Color("reset")`. Because `Color` has no `__eq__`, the code tracks inside/outside with a boolean and emits a color change only when the boundary is crossed, rather than comparing colors.

### Finishing

`finish()` sets a `finished` flag instead of assigning `current = total` (there is no total to assign). From then on:

- `completed` returns the flag, so the table freezes when every bar is done, as before.
- `fraction` returns 1.0, so the finished bar draws full like any finished bar.
- `update` stops counting. This mirrors the determinate mode, where `update` past the total clamps and changes nothing visible; without the guard an indeterminate bar would keep counting forever after `finish`, and `SpeedPart` (which reads `current`) would keep claiming a rate for a bar that is done.
- `animated` returns False, so the painter stops repainting the table for the sweep.

### Parts without a total

`ProgressPart` and `ETAPart` need the total (the count's width, the rate estimate) and show nothing on an indeterminate bar; `ProgressPart`'s digit-width computation skips `None` totals when it looks at the other bars of the table. `PercentagePart` shows nothing while the bar runs and `DONE` once it is finished, which keeps the finished row consistent with the determinate mode. `NamePart`, `MessagePart` and `SpeedPart` need no total and work as usual (`SpeedPart` already hides itself until the first update).

### Redrawing on its own time

The sweep changes with the clock, not with `update`, so the painter cannot wait for a refresh: `TerminalRegion` grew an `animated` property (False by default), `Table` answers it from its rows, and the painter loop repaints every `interval` while any attached region is animated. The details are in `terminal-and-table.md`. `ProgressBar.animated` is `total is None and not finished`, so the repaints stop by themselves when the last indeterminate bar finishes.