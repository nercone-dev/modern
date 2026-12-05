import io
import os

from strip_ansi import strip_ansi

from modern import Table, Terminal, Text
from modern.progressbar import ProgressBar, BarPart, NamePart, PercentagePart, ProgressPart, MessagePart, ETAPart, SpeedPart

from screen import Recorder, Screen

def quiet(width: int = 60) -> Terminal:
    return Terminal(io.StringIO(), interactive=False, size=os.terminal_size((width, 10)))

def plain(lines):
    return [strip_ansi(line) for line in lines]

def test_default_bar_fills_the_terminal_width():
    table = Table()
    bar = ProgressBar("Task", 10, table=table, terminal=quiet(40))
    bar.update(5)
    line, = plain(table.render(40))
    assert Text.measure(line) == 40
    assert line.endswith(" Task  50% ( 5/10)")
    assert line.startswith("━" * 22 + " ")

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
    assert plain(screen.lines()) == ["log", "\u2501" * 17 + " A  50% (2/4)"]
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
