import io
import os

from strip_ansi import strip_ansi

import modern.progressbar.parts as parts
from modern import Table, Terminal, Text, Color
from modern.progressbar import ProgressBar, BarPart, NamePart, PercentagePart, ProgressPart, MessagePart, ETAPart, SpeedPart

from screen import Recorder, Screen

def quiet(width: int = 60) -> Terminal:
    return Terminal(io.StringIO(), interactive=False, size=os.terminal_size((width, 10)))

def plain(lines):
    return [strip_ansi(line) for line in lines]

class FakeTime:
    """A clock the tests set by hand, standing in for the time module of the parts."""

    def __init__(self, now: float = 0.0) -> None:
        self.now = now

    def monotonic(self) -> float:
        return self.now

def test_default_bar_fills_the_terminal_width():
    table = Table()
    bar = ProgressBar("Task", 10, table=table, terminal=quiet(40))
    bar.update(5)
    line, = plain(table.render(40))
    assert Text.measure(line) == 40
    assert line.endswith(" Task  50% ( 5/10)")
    assert line.startswith("━" * 11 + "─" * 11 + " ")

def test_bar_length_follows_progress():
    table = Table()
    bar = ProgressBar("T", 4, table=table, terminal=quiet(), parts=[BarPart(length=8, primary="#", secondary="-")])
    bar.update(1)
    assert plain(table.render(60)) == ["##------"]
    bar.update(10)
    assert bar.current == 4
    assert plain(table.render(60)) == ["########"]

def test_bar_can_go_anywhere_in_the_row():
    table = Table()
    ProgressBar("T", 4, current=2, table=table, terminal=quiet(), parts=[NamePart(), BarPart(length=4, primary="#", secondary="-"), PercentagePart()])
    assert plain(table.render(60)) == ["T ##--  50%"]

def test_rows_line_up():
    table = Table()
    terminal = quiet(50)
    first = ProgressBar("Download", 1000, table=table, terminal=terminal)
    second = ProgressBar("Ex", 20, table=table, terminal=terminal)
    first.update(500)
    second.update(3)
    second.set_message("note")
    lines = plain(table.render(50))
    assert lines[0].index("Download") == lines[1].index("Ex")
    assert lines[0].endswith("Download  50% ( 500/1000)")
    assert lines[1].endswith("Ex        15% (   3/  20) note")
    assert Text.measure(lines[1]) == 50

def test_completed_bar_shows_done():
    table = Table()
    terminal = quiet()
    bar = ProgressBar("A", 3, table=table, terminal=terminal)
    other = ProgressBar("B", 3, table=table, terminal=terminal)
    bar.finish()
    assert bar.completed
    assert not bar.frozen
    assert plain(table.render(60))[0].endswith("A DONE")

def test_finishing_every_bar_freezes_the_table():
    stream = io.StringIO()
    terminal = Terminal(stream, interactive=False, size=os.terminal_size((30, 10)))
    table = Table()
    first = ProgressBar("A", 2, table=table, terminal=terminal)
    second = ProgressBar("B", 2, table=table, terminal=terminal)
    first.finish()
    assert stream.getvalue() == ""
    second.finish()
    assert first.frozen and second.frozen
    assert table.rows == []
    assert terminal.regions == []
    assert plain(stream.getvalue().splitlines()) == ["━" * 23 + " A DONE", "━" * 23 + " B DONE"]
    second.finish()
    assert len(stream.getvalue().splitlines()) == 2

def test_live_bars_on_a_terminal():
    screen = Screen(30)
    terminal = Terminal(Recorder(screen), interactive=True, size=os.terminal_size((30, 10)))
    table = Table()
    bar = ProgressBar("A", 4, table=table, terminal=terminal)
    terminal.write("log\n")
    bar.update(2)
    terminal.redraw()
    assert plain(screen.lines()) == ["log", "━" * 8 + "─" * 9 + " A  50% (2/4)"]
    bar.finish()
    terminal.write("after\n")
    assert plain(screen.lines()) == ["log", "━" * 23 + " A DONE", "after"]

def test_start_later():
    table = Table()
    terminal = quiet()
    bar = ProgressBar("A", 2, table=table, terminal=terminal, start=False)
    assert table.rows == [] and terminal.regions == []
    bar.start()
    assert table.rows == [bar] and terminal.regions == [table]

def test_zero_total():
    table = Table()
    bar = ProgressBar("A", 0, table=table, terminal=quiet())
    assert bar.fraction == 1.0
    assert plain(table.render(60))[0].endswith("A DONE")

def test_eta_and_speed_parts_render():
    table = Table()
    bar = ProgressBar("A", 100, table=table, terminal=quiet(), parts=[BarPart(), NamePart(), SpeedPart(), ETAPart()])
    for _ in range(5):
        bar.update(1)
    line, = plain(table.render(60))
    assert Text.measure(line) <= 60
    assert ETAPart.format(65) == "01:05"
    assert ETAPart.format(3725) == "1:02:05"

def test_bars_on_different_terminals_use_different_tables():
    first = ProgressBar("A", 2, terminal=quiet())
    second = ProgressBar("B", 2, terminal=quiet())
    assert first.table is not second.table
    third = ProgressBar("C", 2, terminal=first.terminal)
    assert third.table is first.table

def test_sweep_easing_is_symmetric_and_bounded():
    ease = BarPart.ease
    assert ease(0.0) == 0.0
    assert ease(0.5) == 0.5
    assert ease(1.0) == 1.0
    for index in range(101):
        t = index / 100
        assert 0.0 <= ease(t) <= 1.0
        assert abs(ease(t) + ease(1 - t) - 1) < 1e-12  # eases in and out alike

def test_indeterminate_bar_sweeps_a_segment(monkeypatch):
    clock = FakeTime(100.0)
    monkeypatch.setattr(parts, "time", clock)
    table = Table()
    ProgressBar("A", table=table, terminal=quiet(), parts=[BarPart(length=10, primary="#", secondary="-"), NamePart()])

    def frame(seconds: float) -> str:
        clock.now = 100.0 + seconds
        return plain(table.render(60))[0]

    assert frame(0.0) == "---------- A"    # the crossing starts left of the track
    assert frame(0.375) == "#--------- A"  # a quarter in, the leading edge reaches the first cell
    assert frame(0.75) == "---####--- A"   # half way, the middle of the track
    assert frame(1.125) == "---------# A"  # three quarters in, the trailing edge is about to leave
    assert frame(1.5) == "---------- A"    # one period later, the crossing starts again
    assert frame(1.875) == "#--------- A"  # and the next period repeats it

def test_sweep_starts_when_the_bar_is_first_drawn(monkeypatch):
    clock = FakeTime(1000.0)
    monkeypatch.setattr(parts, "time", clock)
    table = Table()
    bar = ProgressBar("A", table=table, terminal=quiet(), start=False, parts=[BarPart(length=10, primary="#", secondary="-")])
    bar.start()
    clock.now = 1000.75  # the bar is drawn half a period after it was made
    assert plain(table.render(60))[0].startswith("----------")  # phase 0, not phase 0.5

def test_sweep_switches_color_at_the_segment(monkeypatch):
    clock = FakeTime(0.0)
    monkeypatch.setattr(parts, "time", clock)
    table = Table()
    bar = ProgressBar("A", table=table, terminal=quiet(), parts=[BarPart(length=4, primary="#", secondary="-")])
    table.render(60)  # the first render starts the sweep
    clock.now = 0.75  # half a period in: the segment covers the middle cells
    assert table.render(60)[0] == str(bar.secondary_color) + "-" + str(bar.primary_color) + "##" + str(bar.secondary_color) + "-" + str(Color("reset"))

def test_indeterminate_parts_hide_what_needs_a_total(monkeypatch):
    clock = FakeTime(0.0)
    monkeypatch.setattr(parts, "time", clock)
    table = Table()
    bar = ProgressBar("A", table=table, terminal=quiet(), parts=[BarPart(length=4), NamePart(), PercentagePart(), ProgressPart(), MessagePart(), SpeedPart(), ETAPart()])
    bar.update(1)
    line = plain(table.render(60))[0]
    assert line.startswith("──── A")  # phase 0: the segment has not reached the track yet
    assert "%" not in line and "(" not in line and "DONE" not in line
    bar.set_message("working")
    assert "working" in plain(table.render(60))[0]

def test_finished_indeterminate_bar_is_full_and_done():
    table = Table()
    bar = ProgressBar("A", table=table, terminal=quiet(), parts=[BarPart(length=4, primary="#", secondary="-"), NamePart(), PercentagePart()])
    ProgressBar("B", 1, table=table, terminal=quiet())  # keeps the table alive
    bar.finish()
    assert bar.completed and not bar.frozen
    assert bar.fraction == 1.0
    assert plain(table.render(60))[0] == "#### A DONE"

def test_indeterminate_update_stops_at_finish():
    table = Table()
    bar = ProgressBar("A", table=table, terminal=quiet())
    bar.update(3)
    assert bar.current == 3
    bar.finish()
    bar.update(5)
    assert bar.current == 3

def test_finishing_every_indeterminate_bar_freezes_the_table():
    stream = io.StringIO()
    terminal = Terminal(stream, interactive=False, size=os.terminal_size((30, 10)))
    table = Table()
    first = ProgressBar("A", table=table, terminal=terminal)
    second = ProgressBar("B", table=table, terminal=terminal)
    first.finish()
    assert stream.getvalue() == ""
    second.finish()
    assert first.frozen and second.frozen
    assert table.rows == []
    assert terminal.regions == []
    assert plain(stream.getvalue().splitlines()) == ["━" * 23 + " A DONE", "━" * 23 + " B DONE"]
    second.finish()
    assert len(stream.getvalue().splitlines()) == 2

def test_animated_follows_the_indeterminate_bars():
    table = Table()
    bar = ProgressBar("A", table=table, terminal=quiet())
    other = ProgressBar("B", 10, table=table, terminal=quiet())
    assert bar.animated and not other.animated
    assert table.animated
    bar.finish()
    assert not bar.animated
    assert not table.animated  # the only animated bar has finished; a determinate bar needs no repaints
