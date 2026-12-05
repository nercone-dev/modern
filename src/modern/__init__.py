import os

if os.name == "nt":
    import ctypes
    ctypes.windll.kernel32.SetConsoleMode(ctypes.windll.kernel32.GetStdHandle(-11), 7)

from .text import Text
from .color import Color
from .terminal import Terminal, TerminalRegion, TerminalProxy, TerminalInput
from .table import Table, TableRow, TablePart, TableLayout, TextPart, Alignment
from .logger import Logger, LoggerPart, LogLevel
from .progressbar import ProgressBar, ProgressBarPart

__all__ = ["Text", "Color", "Terminal", "TerminalRegion", "TerminalProxy", "TerminalInput", "Table", "TableRow", "TablePart", "TableLayout", "TextPart", "Alignment", "Logger", "LoggerPart", "LogLevel", "ProgressBar", "ProgressBarPart"]
