from research.build_wikidata_dataset import extract_records, render_record


def _binding(qid="Q42", en_label="Douglas Adams", en_desc="English writer",
             hi_label="डगलस एडम्स", hi_desc="अंग्रेज़ी लेखक"):
    return {
        "item": {"value": f"https://www.wikidata.org/entity/{qid}"},
        "labelEn": {"value": en_label},
        "descriptionEn": {"value": en_desc},
        "labelHi": {"value": hi_label},
        "descriptionHi": {"value": hi_desc},
    }


def test_extract_records_keeps_same_entity_hindi_english_pairs():
    rows, rejected = extract_records({"results": {"bindings": [_binding()]}})
    assert len(rows) == 1
    assert rows[0]["qid"] == "Q42"
    assert rows[0]["english_label"] == "Douglas Adams"
    assert rows[0]["hindi_label"] == "डगलस एडम्स"
    assert rejected["missing_devanagari"] == 0


def test_extract_records_rejects_missing_devanagari_and_deduplicates():
    duplicate = _binding()
    latin_hindi = _binding(
        qid="Q43",
        hi_label="Hindi label",
        hi_desc="Hindi description",
    )
    rows, rejected = extract_records({
        "results": {"bindings": [duplicate, duplicate, latin_hindi]}
    })
    assert [row["qid"] for row in rows] == ["Q42"]
    assert rejected["duplicates"] == 1
    assert rejected["missing_devanagari"] == 1


def test_extract_records_rejects_invalid_qid():
    bad = _binding(qid="not-an-item")
    rows, rejected = extract_records({"results": {"bindings": [bad]}})
    assert rows == []
    assert rejected["invalid_qid"] == 1


def test_render_record_labels_alignment_not_translation():
    rows, _ = extract_records({"results": {"bindings": [_binding()]}})
    rendered = render_record(rows[0])
    assert "English: Douglas Adams. English writer" in rendered
    assert "Hindi: डगलस एडम्स। अंग्रेज़ी लेखक" in rendered
    assert "https://www.wikidata.org/wiki/Q42" in rendered
