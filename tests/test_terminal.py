import io
import os
import sys
import time
from typing import List, Optional, Tuple

from modern import Terminal, TerminalRegion

from screen import Recorder, Screen

class Lines(TerminalRegion):
    def __init__(self, *lines: str, cursor: Optional[Tuple[int, int]] = None):
        self.lines = list(lines)
        self.position = cursor

    def render(self, width: int) -> List[str]:
        return list(self.lines)

    def cursor(self) -> Optional[Tuple[int, int]]:
        return self.position

def make(width: int = 20, height: int = 10) -> Tuple[Terminal, Screen, Recorder]:
    screen = Screen(width)
    stream = Recorder(screen)
    terminal = Terminal(stream, interactive=True, size=os.terminal_size((width, height)), interval=0.001)
    return terminal, screen, stream

def test_write_without_regions_passes_through():
    terminal, screen, stream = make()
    terminal.write("abc")
    terminal.write("def\n")
    assert stream.written == "abcdef\n"

def test_region_stays_below_written_lines():
    terminal, screen, stream = make()
    terminal.write("first\n")
    terminal.attach(Lines("live 1", "live 2"))
    terminal.write("second\n")
    terminal.write("third\n")
    assert screen.lines() == ["first", "second", "third", "live 1", "live 2"]

def test_attach_twice_draws_once():
    terminal, screen, stream = make()
    region = Lines("live")
    terminal.attach(region)
    terminal.attach(region)
    assert screen.lines() == ["live"]

def test_redraw_replaces_old_content():
    terminal, screen, stream = make()
    region = Lines("a long line here", "second", "third")
    terminal.attach(region)
    region.lines = ["short"]
    terminal.redraw()
    assert screen.lines() == ["short"]
    region.lines = ["one", "two", "three", "four"]
    terminal.redraw()
    assert screen.lines() == ["one", "two", "three", "four"]

def test_regions_are_drawn_in_attach_order():
    terminal, screen, stream = make()
    terminal.attach(Lines("a"))
    terminal.attach(Lines("b", "c"))
    assert screen.lines() == ["a", "b", "c"]

def test_partial_line_waits_for_newline_while_live():
    terminal, screen, stream = make()
    region = Lines("live")
    terminal.attach(region)
    terminal.write("par")
    assert screen.lines() == ["live"]
    terminal.write("tial\nrest")
    assert screen.lines() == ["partial", "live"]
    terminal.detach(region)
    assert screen.lines() == ["partial", "rest"]

def test_freeze_keeps_the_last_rendering():
    terminal, screen, stream = make()
    region = Lines("bar 1")
    other = Lines("other")
    terminal.attach(region)
    terminal.attach(other)
    region.lines = ["bar 2"]
    assert terminal.freeze(region)
    assert screen.lines() == ["bar 2", "other"]
    assert not terminal.freeze(region)
    terminal.write("after\n")
    assert screen.lines() == ["bar 2", "after", "other"]

def test_detach_erases():
    terminal, screen, stream = make()
    terminal.write("kept\n")
    region = Lines("gone", "gone too")
    terminal.attach(region)
    assert terminal.detach(region)
    assert screen.lines() == ["kept"]
    assert not terminal.detach(region)

def test_wrapped_lines_are_erased():
    terminal, screen, stream = make(width=10)
    region = Lines("x" * 25, "y" * 10)
    terminal.attach(region)
    region.lines = ["z"]
    terminal.redraw()
    assert screen.lines() == ["z"]

def test_wide_characters_count_as_two_columns():
    terminal, screen, stream = make(width=10)
    region = Lines("あ" * 6)
    terminal.attach(region)
    assert terminal.rows == 2
    region.lines = ["z"]
    terminal.redraw()
    assert screen.lines() == ["z"]

def test_live_area_taller_than_screen_keeps_its_bottom():
    terminal, screen, stream = make(height=4)
    region = Lines("1", "2", "3", "4", "5", "6")
    terminal.attach(region)
    assert screen.lines() == ["4", "5", "6"]
    region.lines = ["a"]
    terminal.redraw()
    assert screen.lines() == ["a"]

def test_cursor_rests_where_the_region_asks():
    terminal, screen, stream = make()
    terminal.attach(Lines("above"))
    terminal.attach(Lines("ask: ", "below", cursor=(0, 5)))
    assert (screen.row, screen.column) == (1, 5)
    terminal.write("log\n")
    assert screen.lines() == ["log", "above", "ask:", "below"]
    assert (screen.row, screen.column) == (2, 5)

def test_cursor_on_a_wrapped_line():
    terminal, screen, stream = make(width=10)
    terminal.attach(Lines("x" * 13, cursor=(0, 13)))
    assert (screen.row, screen.column) == (1, 3)
    terminal.write("log\n")
    assert screen.lines() == ["log", "x" * 10, "xxx"]

def test_refresh_redraws_later():
    terminal, screen, stream = make()
    region = Lines("before")
    terminal.attach(region)
    region.lines = ["after"]
    terminal.refresh()
    deadline = time.monotonic() + 5
    while screen.lines() != ["after"] and time.monotonic() < deadline:
        time.sleep(0.01)
    assert screen.lines() == ["after"]
    terminal.detach(region)
    deadline = time.monotonic() + 5
    while terminal.painter is not None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert terminal.painter is None

def test_print_goes_above_the_live_area(monkeypatch):
    terminal, screen, stream = make()
    monkeypatch.setattr(sys, "stdout", stream)
    region = Lines("live")
    terminal.attach(region)
    assert sys.stdout is not stream
    print("printed")
    assert screen.lines() == ["printed", "live"]
    terminal.detach(region)
    assert sys.stdout is stream

def test_not_interactive_writes_regions_once_when_frozen():
    stream = io.StringIO()
    terminal = Terminal(stream, interactive=False, size=os.terminal_size((20, 10)))
    region = Lines("bar 1")
    terminal.attach(region)
    terminal.write("log\n")
    region.lines = ["bar 2"]
    terminal.redraw()
    terminal.refresh()
    assert stream.getvalue() == "log\n"
    terminal.freeze(region)
    assert stream.getvalue() == "log\nbar 2\n"

def test_not_interactive_detach_writes_nothing():
    stream = io.StringIO()
    terminal = Terminal(stream, interactive=False)
    region = Lines("bar")
    terminal.attach(region)
    terminal.detach(region)
    assert stream.getvalue() == ""

def test_stream_that_is_not_a_tty_is_not_interactive():
    assert not Terminal(io.StringIO()).interactive

def test_partial_line_before_attach_is_kept():
    terminal, screen, stream = make()
    terminal.write("Downloading...")
    region = Lines("bar")
    terminal.attach(region)
    terminal.write("log\n")
    terminal.detach(region)
    assert screen.lines() == ["Downloading...", "log"]

class Broken(TerminalRegion):
    def __init__(self):
        self.broken = False

    def render(self, width: int) -> List[str]:
        if self.broken:
            raise RuntimeError("broken part")
        return ["fine"]

def test_refresh_recovers_after_a_failed_redraw(monkeypatch):
    monkeypatch.setattr("threading.excepthook", lambda arguments: None)
    terminal, screen, stream = make()
    region = Broken()
    terminal.attach(region)
    region.broken = True
    terminal.refresh()
    deadline = time.monotonic() + 5
    while terminal.painter is not None and time.monotonic() < deadline:
        time.sleep(0.01)
    assert terminal.painter is None
    region.broken = False
    other = Lines("other")
    terminal.attach(other)
    other.lines = ["changed"]
    terminal.refresh()
    deadline = time.monotonic() + 5
    while screen.lines() != ["fine", "changed"] and time.monotonic() < deadline:
        time.sleep(0.01)
    assert screen.lines() == ["fine", "changed"]

def test_failed_attach_leaves_nothing_attached(monkeypatch):
    terminal, screen, stream = make()
    monkeypatch.setattr(sys, "stdout", stream)
    region = Broken()
    region.broken = True
    try:
        terminal.attach(region)
    except RuntimeError:
        pass
    assert terminal.regions == []
    assert sys.stdout is stream

def test_size_from_environment_and_fallback(monkeypatch):
    terminal = Terminal(io.StringIO())
    monkeypatch.setenv("COLUMNS", "123")
    monkeypatch.setenv("LINES", "45")
    assert (terminal.width(), terminal.height()) == (123, 45)
    monkeypatch.delenv("COLUMNS")
    monkeypatch.delenv("LINES")
    assert (terminal.width(), terminal.height()) == (80, 24)

def test_close_writes_held_text_and_gives_stdout_back(monkeypatch):
    terminal, screen, stream = make()
    monkeypatch.setattr(sys, "stdout", stream)
    terminal.attach(Lines("ask: ", "below", cursor=(0, 5)))
    print("held", end="")
    terminal.close()
    assert sys.stdout is stream
    assert screen.lines() == ["ask:", "below", "held"]
    assert terminal.regions == []

def test_default_terminal_does_not_wrap_a_proxy(monkeypatch):
    terminal, screen, stream = make()
    monkeypatch.setattr(sys, "stdout", stream)
    region = Lines("live")
    terminal.attach(region)
    assert Terminal(None).stream is stream
    terminal.detach(region)
