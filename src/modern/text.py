import re
import unicodedata
from typing import Union

from .color import Color

class Text:
    # Escape sequences that take no room on the screen: CSI (colors, cursor movement), OSC (titles, hyperlinks) and the other two-character ones.
    escapes = re.compile(r"\x1b\[[0-?]*[ -/]*[@-~]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[ -/]*[0-~]")

    def __init__(self, content: str = "", forground: Union[str, Color] = "default", background: Union[str, Color] = "default") -> None:
        self.content = content
        self.forground = Color(forground)
        self.background = Color(background, background=True)

    def __add__(self, other: Union[str, "Text"]) -> "Text":
        if isinstance(other, Text) and self.forground == other.forground and self.background == other.background:
            return Text(self.content + other.content, self.forground, self.background)
        return Text(f"{self}{other}")

    def __str__(self) -> str:
        return f"{self.forground}{self.background}{self.content}{Color('reset')}"

    @staticmethod
    def measure(string: str) -> int:
        """Return the number of terminal columns string takes up.

        Escape sequences, control characters, combining marks and emoji skin tone modifiers take none, and wide characters (such as CJK) take two.
        Tabs are control characters here: their width depends on the cursor position, so strings with tabs are not measured correctly.
        """
        width = 0
        for character in Text.escapes.sub("", string):
            if unicodedata.combining(character) or unicodedata.category(character) in ("Mn", "Me", "Cf", "Cc"):
                continue
            if "\U0001F3FB" <= character <= "\U0001F3FF":
                continue
            width += 2 if unicodedata.east_asian_width(character) in ("W", "F") else 1
        return width
