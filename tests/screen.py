import re
from typing import List

class Screen:
    """A minimal VT100 screen for tests: it interprets the output of Terminal the way a terminal would.

    It understands printable characters, CR, LF (with ONLCR, as a terminal's output processing does),
    CSI n A/B/C/D (cursor movement), CSI J (erase below) and CSI K (erase line), and ignores SGR (colors).
    Lines wrap at width columns with a pending wrap at the last column, as xterm does.
    The screen grows downward without limit; the cursor cannot move above row 0.
    """

    sequence = re.compile(r"\033\[([0-9;?]*)([A-Za-z])")

    def __init__(self, width: int):
        self.width = width
        self.rows: List[List[str]] = [[]]
        self.row = 0
        self.column = 0
        self.pending_wrap = False

    def feed(self, data: str):
        index = 0
        while index < len(data):
            match = self.sequence.match(data, index)
            if match:
                self.control(match.group(1), match.group(2))
                index = match.end()
                continue
            character = data[index]
            index += 1
            if character == "\r":
                self.column = 0
                self.pending_wrap = False
            elif character == "\n":
                self.column = 0
                self.pending_wrap = False
                self.move_to(self.row + 1)
            else:
                self.put(character)

    def move_to(self, row: int):
        self.row = max(0, row)
        while len(self.rows) <= self.row:
            self.rows.append([])

    def put(self, character: str):
        if self.pending_wrap:
            self.column = 0
            self.move_to(self.row + 1)
            self.pending_wrap = False
        line = self.rows[self.row]
        while len(line) <= self.column:
            line.append(" ")
        line[self.column] = character
        if self.column == self.width - 1:
            self.pending_wrap = True
        else:
            self.column += 1

    def control(self, parameter: str, final: str):
        count = int(parameter) if parameter.isdigit() else 1
        if final == "m":
            return
        self.pending_wrap = False
        if final == "A":
            self.move_to(self.row - count)
        elif final == "B":
            self.move_to(self.row + count)
        elif final == "C":
            self.column = min(self.width - 1, self.column + count)
        elif final == "D":
            self.column = max(0, self.column - count)
        elif final == "J":
            del self.rows[self.row][self.column:]
            del self.rows[self.row + 1:]
        elif final == "K":
            del self.rows[self.row][self.column:]
        else:
            raise ValueError(f"unexpected escape sequence: {parameter}{final}")

    def lines(self) -> List[str]:
        result = ["".join(line).rstrip() for line in self.rows]
        while result and not result[-1]:
            result.pop()
        return result

class Recorder:
    """A text stream that feeds everything written to it to a Screen."""

    def __init__(self, screen: Screen):
        self.screen = screen
        self.written = ""

    def write(self, data: str) -> int:
        self.written += data
        self.screen.feed(data)
        return len(data)

    def flush(self):
        pass

    def isatty(self) -> bool:
        return True
