import weakref
from typing import Any, Dict, List, Optional, Union

from ..color import Color
from ..table import Table, TablePart, TableRow
from ..terminal import Terminal

class ProgressBarPart(TablePart["ProgressBar"]):
    """A part of a ProgressBar. on_update is called each time the bar moves."""

    def on_update(self, bar: "ProgressBar") -> None:
        pass

from .parts import BarPart, NamePart, PercentagePart, ProgressPart, MessagePart

class ProgressBar(TableRow):
    """A progress bar: a TableRow drawn in a Table that stays in the live area of a Terminal while any of its bars is running.

    A bar without a total is indeterminate: instead of a fraction, it shows an animation that runs until the bar finishes.

    When every bar of the table has finished, the table is frozen: the bars are left in the output as they are, and the table empties.
    """

    # The default table of each terminal. A table is drawn on one terminal, so bars on different terminals must not share one.
    default_tables: "weakref.WeakKeyDictionary[Terminal, Table]" = weakref.WeakKeyDictionary()

    def __init__(self, name: str, total: Optional[int] = None, *, current: int = 0, start: bool = True, parts: Optional[List[TablePart["ProgressBar"]]] = None, primary_color: Union[str, Color] = "blue", secondary_color: Union[str, Color] = "grey", table: Optional[Table] = None, terminal: Optional[Terminal] = None) -> None:
        super().__init__(parts if parts is not None else [BarPart(), NamePart(), PercentagePart(), ProgressPart(), MessagePart()])

        self.name = name
        self.total = total
        self.current = current if total is None else min(current, total)
        self.primary_color = Color(primary_color)
        self.secondary_color = Color(secondary_color)

        self.terminal = terminal if terminal is not None else Terminal.default()
        self.table = table if table is not None else ProgressBar.default_table(self.terminal)

        self.scope: Dict[str, Any] = {}  # Any: free storage for parts and users, holding values of any type.

        self.message = ""
        self.started = False
        self.finished = False
        self.frozen = False

        if start:
            self.start()

    @classmethod
    def default_table(cls, terminal: Terminal) -> Table:
        """The table bars on terminal share when none is given."""
        with terminal.lock:
            if terminal not in cls.default_tables:
                cls.default_tables[terminal] = Table()
            return cls.default_tables[terminal]

    @property
    def completed(self) -> bool:
        if self.total is None:
            return self.finished
        return self.current >= self.total

    @property
    def fraction(self) -> float:
        if self.total is None:
            return 1.0 if self.finished else 0.0
        if self.total <= 0:
            return 1.0
        return min(max(self.current / self.total, 0.0), 1.0)

    @property
    def animated(self) -> bool:
        """Whether the bar draws the indeterminate animation, which runs on its own time until the bar finishes."""
        return self.total is None and not self.finished

    def start(self) -> None:
        with self.terminal.lock:
            if self.started:
                return
            self.started = True
            self.table.add(self)
            self.terminal.attach(self.table)
            self.terminal.refresh()

    def update(self, amount: int = 1) -> None:
        # The table lock keeps the painter from rendering the parts while they change.
        with self.table.lock:
            if self.total is None:
                # An indeterminate bar counts the items it has done, and stops counting once it has finished.
                if not self.finished:
                    self.current += amount
            else:
                self.current = min(self.current + amount, self.total)
            for part in self.parts:
                if isinstance(part, ProgressBarPart):
                    part.on_update(self)
        self.terminal.refresh()

    def set_message(self, message: str = "") -> None:
        self.message = message
        self.terminal.refresh()

    def finish(self) -> None:
        with self.terminal.lock:
            if self.frozen:
                return
            if self.total is None:
                self.finished = True
            else:
                self.current = self.total
            if not self.started:
                self.start()

            bars = [row for row in self.table.rows if isinstance(row, ProgressBar)]
            if not all(bar.completed for bar in bars):
                self.terminal.redraw()
                return

            self.terminal.freeze(self.table)
            for row in self.table.clear():
                if isinstance(row, ProgressBar):
                    row.frozen = True
