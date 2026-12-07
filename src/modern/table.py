import threading
from enum import Enum
from typing import Any, Dict, Generic, cast, Hashable, List, Optional, Set, Tuple, TypeVar, Union

from .text import Text
from .color import Color
from .terminal import TerminalRegion

class Alignment(Enum):
    LEFT   = "left"
    RIGHT  = "right"
    CENTER = "center"

    def pad(self, text: str, width: int) -> Tuple[str, str]:
        """The spaces to put before and after text so that it fills width columns."""
        space = max(0, width - Text.measure(text))
        if self is Alignment.RIGHT:
            return " " * space, ""
        elif self is Alignment.CENTER:
            return " " * (space // 2), " " * (space - space // 2)
        else:
            return "", " " * space

Row = TypeVar("Row", bound="TableRow", contravariant=True)

class TablePart(Generic[Row]):
    """One cell of a TableRow. The type parameter is the type of row the part can render.

    The cells of every row in a Table that share a column (see column) are drawn at the same position and padded to the same width.
    A flexible part takes the width left over by the other columns; when there are several flexible columns, they share it equally.
    In a column where some rows have a flexible part and others a fixed one, the column is as wide as its fixed cells, and the flexible parts get that width.
    """

    flexible: bool = False
    align: Alignment = Alignment.LEFT

    def column(self) -> Hashable:
        """The key that puts this part in the same column as the parts of other rows. Parts of the same type share a column by default."""
        return cast(Hashable, type(self))  # cast: classes are hashable, but mypy does not see a class as Hashable.

    def render(self, row: Row, width: Optional[int]) -> str:
        """Return the text of this cell. width is the width of the column for a flexible part, and None for the others.

        The text may contain ANSI escape sequences and newlines; each line after the first is drawn below the first, in the same column.
        A text that is empty (apart from escape sequences) in every row of the table hides the column, unless a part of the column is flexible.
        """
        raise NotImplementedError

class TextPart(TablePart["TableRow"]):
    """A fixed text."""

    def __init__(self, text: str, color: Union[str, Color] = "default") -> None:
        self.text = text
        self.color = Color(color)

    def render(self, row: "TableRow", width: Optional[int]) -> str:
        return str(self.color) + self.text + str(Color("reset"))

Column = Tuple[Hashable, int]

class TableRow:
    """A line made of parts, drawn by a Table."""

    def __init__(self, parts: Optional[List["TablePart[Any]"]] = None) -> None:
        # Any: the parts of a subclass render that subclass, so this list is narrowed by the subclass, not here.
        self.parts: List["TablePart[Any]"] = parts if parts is not None else []

    def columns(self) -> List[Column]:
        """The column of each part, in order. The n-th part of a row with a given column key is in column (key, n)."""
        seen: Dict[Hashable, int] = {}
        result: List[Column] = []
        for part in self.parts:
            key = part.column()
            index = seen.get(key, 0)
            seen[key] = index + 1
            result.append((key, index))
        return result

class TableLayout:
    """The columns of a Table at one width, worked out once and used to render each of its rows."""

    def __init__(self, columns: List[Column], widths: Dict[Column, int], alignments: Dict[Column, Alignment], cells: Dict[int, Dict[Column, str]], separator: str) -> None:
        self.columns = columns
        self.widths = widths
        self.alignments = alignments
        self.cells = cells
        self.separator = separator

    def offset(self, row: TableRow, part: "TablePart[Any]") -> Optional[int]:
        """The column at which part starts on the first line of row, or None when its column is hidden."""
        for column, candidate in zip(row.columns(), row.parts):
            if candidate is not part:
                continue
            if column not in self.widths:
                return None
            position = 0
            for other in self.columns:
                if other == column:
                    return position
                position += self.widths[other] + Text.measure(self.separator)
        return None

    def render(self, row: TableRow) -> List[str]:
        texts: Dict[Column, List[str]] = {}
        fixed = self.cells.get(id(row), {})
        for column, part in zip(row.columns(), row.parts):
            if column not in self.widths:
                continue
            if part.flexible:
                text = part.render(row, self.widths[column])
            elif column in fixed:
                text = fixed[column]
            else:
                text = part.render(row, None)
            texts[column] = text.split("\n")

        height = max((len(lines) for lines in texts.values()), default=1)
        result: List[str] = []

        for index in range(height):
            cells = [texts[column][index] if column in texts and index < len(texts[column]) else "" for column in self.columns]
            filled = [position for position, cell in enumerate(cells) if Table.visible(cell)]
            if not filled:
                result.append("")
                continue

            last = filled[-1]
            pieces: List[str] = []
            for position in range(last + 1):
                column = self.columns[position]
                before, after = self.alignments[column].pad(cells[position], self.widths[column])
                pieces.append(before + cells[position] + (after if position < last else ""))
            result.append(self.separator.join(pieces))

        return result

class Table(TerminalRegion):
    """Rows whose parts line up in columns. A Table is a TerminalRegion, so it can be attached to a Terminal as it is."""

    def __init__(self, rows: Optional[List[TableRow]] = None, *, separator: str = " ") -> None:
        self.rows: List[TableRow] = list(rows) if rows is not None else []
        self.separator = separator
        self.lock = threading.RLock()

    def add(self, row: TableRow) -> None:
        with self.lock:
            if not any(other is row for other in self.rows):
                self.rows.append(row)

    def remove(self, row: TableRow) -> bool:
        with self.lock:
            for index, other in enumerate(self.rows):
                if other is row:
                    del self.rows[index]
                    return True
            return False

    def clear(self) -> List[TableRow]:
        with self.lock:
            removed = self.rows
            self.rows = []
            return removed

    def columns(self) -> List[Column]:
        """Every column of every row. Each row's columns stay in the order of its parts; where two rows disagree, the earlier row wins."""
        with self.lock:
            result: List[Column] = []
            for row in self.rows:
                index = 0
                for column in row.columns():
                    if column in result:
                        index = result.index(column) + 1
                    else:
                        result.insert(index, column)
                        index += 1
            return result

    def layout(self, width: int) -> TableLayout:
        """Render the cells of fixed parts and work out the width of every column for a line width columns wide."""
        with self.lock:
            columns = self.columns()
            cells: Dict[int, Dict[Column, str]] = {}
            alignments: Dict[Column, Alignment] = {}
            flexible: Set[Column] = set()

            for row in self.rows:
                rendered: Dict[Column, str] = {}
                for column, part in zip(row.columns(), row.parts):
                    alignments.setdefault(column, part.align)
                    if part.flexible:
                        flexible.add(column)
                    else:
                        rendered[column] = part.render(row, None)
                cells[id(row)] = rendered

            widths: Dict[Column, int] = {}
            for column in columns:
                texts = [rendered[column] for rendered in cells.values() if column in rendered]
                if column not in flexible and not any(Table.visible(text) for text in texts):
                    continue
                widths[column] = max((Text.measure(line) for text in texts for line in text.split("\n")), default=0)

            # Only columns made of flexible parts alone stretch; a column that also has fixed cells keeps their width.
            stretching = [column for column in columns if column in flexible and not any(column in rendered for rendered in cells.values())]
            shown = [column for column in columns if column in widths]
            used = sum(widths[column] for column in shown if column not in stretching) + Text.measure(self.separator) * max(0, len(shown) - 1)
            free = max(0, width - used)
            for index, column in enumerate(stretching):
                widths[column] = free // len(stretching) + (1 if index < free % len(stretching) else 0)

            return TableLayout(shown, widths, {column: alignments[column] for column in shown}, cells, self.separator)

    def render(self, width: int) -> List[str]:
        with self.lock:
            layout = self.layout(width)
            return [line for row in self.rows for line in layout.render(row)]

    @property
    def animated(self) -> bool:
        """Whether any row draws an animation of its own time, such as an indeterminate progress bar."""
        with self.lock:
            return any(getattr(row, "animated", False) for row in self.rows)

    @staticmethod
    def visible(text: str) -> bool:
        """Whether text has anything but escape sequences in it."""
        return Text.escapes.sub("", text) != ""
