import io
import os

from strip_ansi import strip_ansi

from modern import Logger, LogLevel, Table, Terminal, TextPart
from modern.logger import NamePart, LevelPart, MessagePart

def setup(width: int = 40):
    stream = io.StringIO()
    terminal = Terminal(stream, interactive=False, size=os.terminal_size((width, 10)))
    return stream, terminal, Table()

def test_names_line_up_across_loggers():
    stream, terminal, table = setup()
    main = Logger("Main", table=table, terminal=terminal, parts=[NamePart(), LevelPart(), MessagePart()])
    sub = Logger("Subsystem", table=table, terminal=terminal, parts=[NamePart(), LevelPart(), MessagePart()])
    main.info("one")
    sub.warning("two")
    assert strip_ansi(stream.getvalue()).splitlines() == ["Main      INFO     one", "Subsystem WARNING  two"]

def test_multiline_message_is_indented():
    stream, terminal, table = setup()
    logger = Logger("Main", table=table, terminal=terminal, parts=[NamePart(), MessagePart()])
    logger.info("one\ntwo")
    assert strip_ansi(stream.getvalue()).splitlines() == ["Main one", "     two"]

def test_parts_after_the_message_reach_the_right_edge():
    stream, terminal, table = setup(30)
    logger = Logger("Main", table=table, terminal=terminal, parts=[NamePart(), MessagePart(), TextPart("end")])
    logger.info("hi")
    line, = strip_ansi(stream.getvalue()).splitlines()
    assert len(line) == 30
    assert line.startswith("Main hi ")
    assert line.endswith(" end")

def test_display_level_filters():
    stream, terminal, table = setup()
    logger = Logger("Main", table=table, terminal=terminal, display_level=LogLevel.WARNING, parts=[MessagePart()])
    logger.info("hidden")
    logger.error("shown")
    assert strip_ansi(stream.getvalue()).splitlines() == ["shown"]

def test_log_file_has_no_escape_sequences(tmp_path):
    stream, terminal, table = setup()
    path = tmp_path / "log.txt"
    logger = Logger("Main", table=table, terminal=terminal, filepath=path, parts=[NamePart(), MessagePart()])
    logger.info("hello")
    assert path.read_text() == "Main hello\n"

def test_prompt_reads_a_line_when_stdin_is_not_a_terminal(monkeypatch):
    stream, terminal, table = setup()
    logger = Logger("Main", table=table, terminal=terminal, parts=[MessagePart()])
    monkeypatch.setattr("sys.stdin", io.StringIO("maybe\nN\n"))
    assert logger.prompt("Continue?", choices=["Y", "n"]) == "n"
    assert strip_ansi(stream.getvalue()).splitlines() == ["Continue? [Y/n] ", "Continue? [Y/n] "]

def test_prompt_default_on_empty_answer(monkeypatch):
    stream, terminal, table = setup()
    logger = Logger("Main", table=table, terminal=terminal, parts=[MessagePart()])
    monkeypatch.setattr("sys.stdin", io.StringIO("\n"))
    assert logger.prompt("Name?", default="x") == "x"
    monkeypatch.setattr("sys.stdin", io.StringIO(""))
    assert logger.prompt("Name?", default="y") == "y"

def test_match():
    assert Logger.match("abc", None) == "abc"
    assert Logger.match("y", ["Y", "n"]) == "Y"
    assert Logger.match("", ["Y", "n"]) is None
    assert Logger.match("x", ["Y", "n"]) is None

from typing import List

from modern.terminal import TerminalInput

from screen import Recorder, Screen

class Keys(TerminalInput):
    def __init__(self, keys: str):
        self.keys = list(keys)

    def __enter__(self):
        return self

    def __exit__(self, *exception):
        pass

    def read(self) -> str:
        return self.keys.pop(0) if self.keys else ""

def interactive_logger(width: int = 40):
    screen = Screen(width)
    terminal = Terminal(Recorder(screen), interactive=True, size=os.terminal_size((width, 10)))
    return screen, Logger("Main", table=Table(), terminal=terminal, parts=[NamePart(), MessagePart()])

def test_prompt_edits_and_answers():
    screen, logger = interactive_logger()
    value = logger.ask(Keys("nx\x7f\r"), "Go? [Y/n] ", "Go? ", LogLevel.INFO, "Y", ["Y", "n"], False, None)
    assert value == "n"
    assert strip_ansi("\n".join(screen.lines())) == "Main Go? n"

def test_prompt_skips_escape_sequences():
    screen, logger = interactive_logger()
    value = logger.ask(Keys("a\x1bOAb\x1b[1;5Cc\r"), "? ", "? ", LogLevel.INFO, None, None, False, None)
    assert value == "abc"

def test_prompt_default_at_end_of_input():
    screen, logger = interactive_logger()
    assert logger.ask(Keys(""), "? ", "? ", LogLevel.INFO, "d", None, False, None) == "d"

def test_prompt_interrupt():
    screen, logger = interactive_logger()
    try:
        logger.ask(Keys("ab\x03"), "? ", "? ", LogLevel.INFO, None, None, False, None)
        assert False
    except KeyboardInterrupt:
        pass
    assert logger.terminal.regions == []
    assert logger.ask(Keys("\x03"), "? ", "? ", LogLevel.INFO, "d", None, True, "i") == "i"

def test_prompt_cursor_follows_typing():
    screen, logger = interactive_logger()
    keys = Keys("ab")
    positions: List[tuple] = []
    original = keys.read
    def read() -> str:
        positions.append((screen.row, screen.column))
        return original() or "\r"
    keys.read = read
    logger.ask(keys, "? ", "? ", LogLevel.INFO, None, None, False, None)
    assert positions[:3] == [(0, 7), (0, 8), (0, 9)]
