from typing import List, Optional

from modern import Alignment, Table, TablePart, TableRow, Text, TextPart

class Fixed(TablePart):
    def __init__(self, text: str, align: Alignment = Alignment.LEFT):
        self.text = text
        self.align = align

    def render(self, row: TableRow, width: Optional[int]) -> str:
        return self.text

class Other(Fixed):
    pass

class Fill(TablePart):
    flexible = True

    def __init__(self, character: str = "#"):
        self.character = character
        self.widths: List[Optional[int]] = []

    def render(self, row: TableRow, width: Optional[int]) -> str:
        self.widths.append(width)
        return self.character * (width or 0)

def test_parts_of_the_same_type_line_up():
    table = Table([TableRow([Fixed("a"), Other("x")]), TableRow([Fixed("long"), Other("y")])])
    assert table.render(80) == ["a    x", "long y"]

def test_right_and_center_alignment():
    table = Table([TableRow([Fixed("1", Alignment.RIGHT), Other("a", Alignment.CENTER), Fixed("|")]), TableRow([Fixed("100", Alignment.RIGHT), Other("abcde", Alignment.CENTER), Fixed("|")])])
    assert table.render(80) == ["  1   a   |", "100 abcde |"]

def test_flexible_part_fills_the_remaining_width():
    fill = Fill()
    table = Table([TableRow([fill, Fixed("name")])])
    assert table.render(20) == ["#" * 15 + " name"]
    assert fill.widths == [15]

def test_flexible_parts_share_the_width():
    table = Table([TableRow([Fill("a"), Fixed("|"), Other("b")])])
    table.rows[0].parts.append(Fill("c"))
    lines = table.render(12)
    assert lines == ["aaaa | b ccc"]
    assert len(lines[0]) == 12

def test_multiline_cell_leaves_other_columns_blank():
    row = TableRow([Fixed("a"), Other("one\ntwo"), TextPart("end")])
    assert Table([row]).render(80)[1] == "  two"

def test_flexible_width_never_goes_negative():
    table = Table([TableRow([Fill(), Fixed("x" * 30)])])
    assert table.render(10) == [" " + "x" * 30]

def test_empty_column_is_hidden():
    table = Table([TableRow([Fixed("a"), Other(""), Fixed("b")]), TableRow([Fixed("c"), Other(""), Fixed("d")])])
    assert table.render(80) == ["a b", "c d"]

def test_column_shown_when_any_row_has_text():
    table = Table([TableRow([Fixed("a"), Other(""), TextPart("b")]), TableRow([Fixed("c"), Other("zz"), TextPart("d")])])
    assert [line.replace("\033[39m", "").replace("\033[0m", "") for line in table.render(80)] == ["a    b", "c zz d"]

def test_trailing_empty_cells_add_no_padding():
    table = Table([TableRow([Fixed("a"), Other("")]), TableRow([Fixed("bbb"), Other("x")])])
    assert table.render(80) == ["a", "bbb x"]

def test_last_cell_is_not_padded():
    table = Table([TableRow([Fixed("a"), Other("x")]), TableRow([Fixed("b"), Other("xxxx")])])
    assert table.render(80) == ["a x", "b xxxx"]

def test_multiline_cell_continues_in_its_column():
    row = TableRow([Fixed("name"), Other("one\ntwo\nthree")])
    assert Table([row]).render(80) == ["name one", "     two", "     three"]

def test_two_parts_of_the_same_type_in_a_row():
    table = Table([TableRow([Fixed("a"), Fixed("b")]), TableRow([Fixed("ccc"), Fixed("d")])])
    assert table.render(80) == ["a   b", "ccc d"]

def test_columns_merge_in_part_order():
    table = Table([TableRow([Fixed("a"), Other("c")]), TableRow([Fixed("a"), TextPart("b"), Other("c")])])
    keys = [column for column, index in table.columns()]
    assert keys == [Fixed, TextPart, Other]

def test_custom_column_key_joins_different_types():
    class Named(Fixed):
        def column(self):
            return "shared"

    class Again(Fixed):
        def column(self):
            return "shared"

    table = Table([TableRow([Named("a"), Other("x")]), TableRow([Again("long"), Other("y")])])
    assert table.render(80) == ["a    x", "long y"]

def test_wide_characters_line_up():
    table = Table([TableRow([Fixed("ああ"), Other("x")]), TableRow([Fixed("abc"), Other("y")])])
    lines = table.render(80)
    assert lines == ["ああ x", "abc  y"]
    assert Text.measure(lines[0]) == Text.measure(lines[1])

def test_escape_sequences_take_no_width():
    table = Table([TableRow([Fixed("\033[31ma\033[0m"), Other("x")]), TableRow([Fixed("bb"), Other("y")])])
    assert table.render(80) == ["\033[31ma\033[0m  x", "bb y"]

def test_offset():
    second = Other("x")
    hidden = TextPart("")
    row = TableRow([Fixed("abc"), hidden, second])
    layout = Table([row, TableRow([Fixed("a")])]).layout(80)
    assert layout.offset(row, second) == 4
    assert layout.offset(row, hidden) is None

def test_separator():
    table = Table([TableRow([Fixed("a"), Other("b")])], separator=" | ")
    assert table.render(80) == ["a | b"]

def test_add_and_remove():
    table = Table()
    row = TableRow([Fixed("a")])
    table.add(row)
    table.add(row)
    assert table.rows == [row]
    assert table.remove(row)
    assert not table.remove(row)
    table.add(row)
    assert table.clear() == [row]
    assert table.rows == []

class FixedFill(TablePart):
    def column(self):
        return Fill

    def render(self, row: TableRow, width: Optional[int]) -> str:
        return "-" * 5

def test_mixed_flexible_and_fixed_column_keeps_the_fixed_width():
    table = Table([TableRow([Fill("#"), Other("a")]), TableRow([FixedFill(), Other("b")])])
    assert table.render(40) == ["##### a", "----- b"]

def test_spaces_are_content():
    table = Table([TableRow([Fixed("a"), Other("  "), TextPart("b")])])
    assert [line.replace("\033[39m", "").replace("\033[0m", "") for line in table.render(80)] == ["a    b"]

def test_cell_of_escape_sequences_only_is_empty():
    table = Table([TableRow([Fixed("a"), Other("\033[31m\033[0m"), TextPart("b")])])
    assert [line.replace("\033[39m", "").replace("\033[0m", "") for line in table.render(80)] == ["a b"]
