# Logger

```python
from modern import Logger

log = Logger("Main")
log.info("Hello")
answer = log.prompt("Continue?", default="Y", choices=["Y", "n"])
```

A logger is a row of a [table](table.md): the parts of all loggers of the same table line up, so the names and levels of several loggers form columns.

Options of `Logger(process_name, *, parts=None, primary_color="cyan", display_level=LogLevel.INFO, filepath=None, table=None, terminal=None)`:

- `parts`: the default is `[TimestampPart(), NamePart(), LevelPart(), MessagePart()]`.
- `filepath`: a file each line is also appended to, without colors.
- `table`: by default, all loggers share `Logger.default_table`.
- `terminal`: by default, `Terminal.default()`. Lines are written above any live progress bars.

`MessagePart` holds the logged text. It is flexible: parts after it are pushed to the right edge of the terminal. The lines of a multi-line message start in the same column.

## Prompts

`prompt(content, *, level=LogLevel.INFO, default=None, choices=None, show_choices=True, interrupt_ignore=False, interrupt_default=None)` asks a question on a logger line and returns the answer. The question stays in the live area while the answer is typed, so progress bars keep running below or above it.

- With `choices`, only one of them is accepted (case is ignored), and they are shown after the question unless `show_choices` is false.
- An empty answer is `default`.
- Ctrl+C raises `KeyboardInterrupt`, or with `interrupt_ignore`, answers `interrupt_default` (or `default`).
- At the end of input, `default` is returned, or `EOFError` raised without one.
- Arrow and function keys are ignored.
- When standard input or output is not a terminal, the question is written as a line and the answer is read a line at a time.
