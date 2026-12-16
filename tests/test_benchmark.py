from research.benchmark import describe_output, repetition_ratio


def test_repetition_ratio_handles_short_and_unique_text():
    assert repetition_ratio("ab") == 0.0
    assert repetition_ratio("abcdef") == 0.0


def test_repetition_ratio_detects_repeated_trigrams():
    assert repetition_ratio("aaaaaa") > 0.5


def test_describe_output_reports_hindi_script_ratio():
    metrics = describe_output("भारत India")
    assert metrics["characters"] == 10
    assert metrics["devanagari_character_ratio"] > 0
    assert metrics["latin_letter_ratio"] > 0


def test_describe_output_marks_empty_generation():
    metrics = describe_output("  \n")
    assert metrics["empty"] is True
    assert metrics["unique_character_ratio"] == 0.0
