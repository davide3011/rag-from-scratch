"""Test Stage 9: validazione strutturale Markdown."""
from conversione._pipeline.stage9_validate import validate_markdown


def test_valid_document():
    md = "# Titolo\n\nTesto.\n\n## Sezione\n\nContenuto.\n"
    result = validate_markdown(md)
    assert result.is_valid
    assert not result.errors


def test_level_jump_detected():
    md = "# A\n\n### B\n\nTesto.\n"
    result = validate_markdown(md)
    assert not result.is_valid
    assert any("salto" in e.lower() or "livello" in e.lower() for e in result.errors)


def test_no_headers_warning():
    md = "Testo senza nessun header.\n\nAltro paragrafo.\n"
    result = validate_markdown(md)
    assert any("header" in w.lower() or "strutturato" in w.lower() for w in result.warnings)


def test_inconsistent_table_warning():
    md = "# Titolo\n\nTesto.\n\n| A | B |\n|---|---|\n| 1 | 2 | 3 |\n"
    result = validate_markdown(md)
    assert any("tabelle" in w.lower() or "colonne" in w.lower() for w in result.warnings)


def test_to_dict():
    md = "# A\n\nTesto.\n"
    d = validate_markdown(md).to_dict()
    assert "valid" in d
    assert "errors" in d
    assert "warnings" in d
