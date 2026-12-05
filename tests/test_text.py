from modern import Text

def test_measure_ignores_escape_sequences():
    assert Text.measure("\033[31mabc\033[0m") == 3

def test_measure_counts_wide_characters_twice():
    assert Text.measure("あa") == 3

def test_measure_ignores_combining_characters():
    assert Text.measure("é") == 1

def test_measure_ignores_hyperlinks():
    assert Text.measure("\033]8;;https://example.com\033\\link\033]8;;\033\\") == 4

def test_measure_ignores_skin_tone_modifiers():
    assert Text.measure("\U0001F44D\U0001F3FD") == 2
