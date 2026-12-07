import os
import sys
from enum import Enum
from typing import Optional, Any, Union, List, Dict, Tuple
from strip_ansi import strip_ansi

if os.name == "nt":
    import msvcrt
else:
    import fcntl

from ..text import Text
from ..color import Color
from ..table import Table, TablePart, TableRow
from ..terminal import Terminal, TerminalInput, TerminalRegion

class LogLevel(Enum):
    DEBUG    = "DEBUG"
    INFO     = "INFO"
    WARNING  = "WARNING"
    ERROR    = "ERROR"
    CRITICAL = "CRITICAL"

    def __ge__(self: "LogLevel", other: "LogLevel") -> bool:
        return list(LogLevel).index(self) >= list(LogLevel).index(other)

    def color(self) -> Color:
        if self is LogLevel.DEBUG:
            return Color("gray")
        elif self is LogLevel.INFO:
            return Color("blue")
        elif self is LogLevel.WARNING:
            return Color("yellow")
        elif self is LogLevel.ERROR:
            return Color("red")
        elif self is LogLevel.CRITICAL:
            return Color("red", background=True) + Color("white")
        else:
            return Color("gray")

    @staticmethod
    def max_width() -> int:
        return max((len(level.value) for level in list(LogLevel)))

class LoggerPart(TablePart["Logger"]):
    """A part of a Logger. on_log is called before each line is logged, and on_prompt before each prompt."""

    def on_log(self, logger: "Logger") -> None:
        pass

    def on_prompt(self, logger: "Logger") -> None:
        pass

from .parts import TimestampPart, NamePart, LevelPart, MessagePart

class LoggerPrompt(TerminalRegion):
    """The line a Logger asks a question on, kept in the live area while the answer is typed."""

    def __init__(self, logger: "Logger", level: LogLevel) -> None:
        self.logger = logger
        self.level = level
        self.state: Tuple[str, Optional[str]] = ("", None)
        self.position: Optional[Tuple[int, int]] = None

    def show(self, text: str, caret: Optional[str]) -> None:
        """Show text as the message. caret is the part of text before the cursor, or None to leave the cursor below."""
        self.state = (text, caret)

    def render(self, width: int) -> List[str]:
        text, caret = self.state
        lines, offset = self.logger.lines(text, self.level, width)
        if caret is None or offset is None:
            self.position = None
        else:
            before = caret.split("\n")
            self.position = (len(before) - 1, offset + Text.measure(before[-1]))
        return lines

    def cursor(self) -> Optional[Tuple[int, int]]:
        return self.position

class Logger(TableRow):
    """Writes log lines, made of parts that line up with the parts of the other loggers of the same table."""

    default_table: Table = Table()

    def __init__(self, process_name: str, *, parts: Optional[List[TablePart["Logger"]]] = None, primary_color: Union[str, Color] = "cyan", display_level: LogLevel = LogLevel.INFO, filepath: Optional[Union[str, os.PathLike]] = None, table: Optional[Table] = None, terminal: Optional[Terminal] = None) -> None:
        super().__init__(parts if parts is not None else [TimestampPart(), NamePart(), LevelPart(), MessagePart()])

        self.process_name = process_name
        self.primary_color = Color(primary_color)
        self.display_level = display_level
        self.filepath = filepath

        self.table = table if table is not None else Logger.default_table
        self.terminal = terminal if terminal is not None else Terminal.default()

        self.scope: Dict[str, Any] = {}  # Any: free storage for parts and users, holding values of any type.

        self.level = display_level
        self.message = ""

        self.table.add(self)

    def lines(self, content: str, level: LogLevel, width: int) -> Tuple[List[str], Optional[int]]:
        """Render content as this logger's line at width columns. Also returns the column the message starts at, or None without a MessagePart."""
        with self.table.lock:
            self.message = content
            self.level = level
            layout = self.table.layout(width)
            offset = next((layout.offset(self, part) for part in self.parts if isinstance(part, MessagePart)), None)
            return layout.render(self), offset

    def format(self, content: str = "", level: LogLevel = LogLevel.INFO, width: Optional[int] = None) -> str:
        lines, offset = self.lines(content, level, width if width is not None else self.terminal.width())
        return "\n".join(lines)

    def log(self, content: str = "", *, level: LogLevel = LogLevel.INFO) -> None:
        if not level >= self.display_level:
            return

        for part in self.parts:
            if isinstance(part, LoggerPart):
                part.on_log(self)

        line = self.format(content, level)
        self.terminal.write(line + "\n")
        self.record(line)

    def debug(self, content: str = "") -> None:
        self.log(content, level=LogLevel.DEBUG)

    def info(self, content: str = "") -> None:
        self.log(content, level=LogLevel.INFO)

    def warning(self, content: str = "") -> None:
        self.log(content, level=LogLevel.WARNING)

    def error(self, content: str = "") -> None:
        self.log(content, level=LogLevel.ERROR)

    def critical(self, content: str = "") -> None:
        self.log(content, level=LogLevel.CRITICAL)

    def record(self, line: str) -> None:
        """Append line, without escape sequences, to the log file, if there is one."""
        if not self.filepath:
            return
        with open(self.filepath, "a") as f:
            if os.name == "nt":
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)
                f.seek(0, os.SEEK_END)
            else:
                fcntl.flock(f, fcntl.LOCK_EX)
            f.write(f"{strip_ansi(line)}\n")

    def prompt(self, content: str = "", *, level: LogLevel = LogLevel.INFO, default: Optional[str] = None, choices: Optional[List[str]] = None, show_choices: bool = True, interrupt_ignore: bool = False, interrupt_default: Optional[str] = None) -> str:
        """Ask a question on a line of this logger and return the answer. The line stays in the live area while the answer is typed.

        With choices, only one of them is accepted (case is ignored). An empty answer is default.
        When standard input is not a terminal, the answer is read a line at a time.
        """
        question = content
        if choices and show_choices:
            question += f" [{'/'.join(choices)}]"
        if not question.endswith(" "):
            question += " "

        for part in self.parts:
            if isinstance(part, LoggerPart):
                part.on_prompt(self)

        answered = content if content.endswith(" ") else content + " "

        keyboard = TerminalInput()
        if keyboard.interactive and self.terminal.interactive:
            value = self.ask(keyboard, question, answered, level, default, choices, interrupt_ignore, interrupt_default)
        else:
            value = self.ask_line(question, level, default, choices)

        self.record(self.format(answered + value, level))
        return value

    def ask(self, keyboard: TerminalInput, question: str, answered: str, level: LogLevel, default: Optional[str], choices: Optional[List[str]], interrupt_ignore: bool, interrupt_default: Optional[str]) -> str:
        region = LoggerPrompt(self, level)
        typed: List[str] = []

        def show() -> None:
            if typed:
                text = question + "".join(typed)
                region.show(text, text)
            elif default is not None:
                region.show(question + f"{Color('gray')}{default}{Color('reset')}", question)
            else:
                region.show(question, question)

        show()
        value: Optional[str] = None

        with keyboard:
            self.terminal.attach(region)
            try:
                while value is None:
                    character = self.read_key(keyboard)
                    if character is None:
                        continue

                    if character == "":
                        if default is None:
                            raise EOFError
                        value = default

                    elif character in ("\r", "\n"):
                        value = Logger.match("".join(typed) if typed else (default or ""), choices)

                    elif character == "\x03":
                        if not interrupt_ignore:
                            raise KeyboardInterrupt
                        value = interrupt_default if interrupt_default is not None else (default or "")

                    elif character in ("\x7f", "\x08"):
                        if typed:
                            typed.pop()
                            show()
                            self.terminal.redraw()

                    elif " " <= character <= "~" or ord(character) > 127:
                        typed.append(character)
                        show()
                        self.terminal.redraw()

                return value
            finally:
                if value is not None:
                    region.show(answered + value, None)
                else:
                    text, caret = region.state
                    region.show(text, None)
                self.terminal.freeze(region)

    @staticmethod
    def read_key(keyboard: TerminalInput) -> Optional[str]:
        """The next character to edit with, or None when the keyboard sent something that is not text.

        None is returned for the keys whose bytes are consumed here: escape sequences (CSI and SS3,
        as sent by arrow and function keys) and, on Windows, the prefix byte of a special key.
        """
        character = keyboard.read()

        if character == "\x1b" and os.name != "nt":
            introducer = keyboard.read()
            if introducer == "[":
                while True:
                    final = keyboard.read()
                    if not final or "@" <= final <= "~":
                        break
            elif introducer == "O":
                keyboard.read()
            return None

        if os.name == "nt" and character in ("\x00", "\xe0"):
            keyboard.read()
            return None

        return character

    def ask_line(self, question: str, level: LogLevel, default: Optional[str], choices: Optional[List[str]]) -> str:
        while True:
            self.terminal.write(self.format(question, level) + "\n")
            answer = sys.stdin.readline()
            if answer == "":
                if default is not None:
                    return default
                raise EOFError
            value = Logger.match(answer.rstrip("\r\n") or (default or ""), choices)
            if value is not None:
                return value

    @staticmethod
    def match(answer: str, choices: Optional[List[str]]) -> Optional[str]:
        """The accepted form of answer: answer itself without choices, otherwise the choice it names, ignoring case, or None."""
        if not choices:
            return answer
        if answer in choices:
            return answer
        for choice in choices:
            if answer and choice.lower() == answer.lower():
                return choice
        return None
