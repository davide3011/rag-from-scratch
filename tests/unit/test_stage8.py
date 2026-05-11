"""Test Stage 8: normalizzazione gerarchia Markdown."""
from conversione._pipeline.stage8_normalize import normalize_hierarchy


def test_level_jump_repaired():
    md = "# A\n\n#### B\n\nTesto\n"
    result, stats = normalize_hierarchy(md)
    assert "## B" in result
    assert "#### B" not in result
    assert stats["n_level_jumps_repaired"] == 1


def test_valid_hierarchy_unchanged():
    md = "# A\n\n## B\n\nTesto\n\n### C\n\nTesto\n"
    result, stats = normalize_hierarchy(md)
    assert "# A" in result
    assert "## B" in result
    assert "### C" in result
    assert stats["n_level_jumps_repaired"] == 0


def test_empty_header_removed():
    md = "# Titolo\n\n## Vuoto\n\n## Con contenuto\n\nTesto.\n"
    result, stats = normalize_hierarchy(md)
    assert "## Vuoto" not in result
    assert "## Con contenuto" in result
    assert stats["n_empty_headers_removed"] == 1


def test_duplicate_consecutive_header_collapsed():
    md = "# Titolo\n\n# Titolo\n\nTesto.\n"
    result, stats = normalize_hierarchy(md)
    assert result.count("# Titolo") == 1
    assert stats["n_duplicate_headers_removed"] == 1


def test_multiple_jumps():
    md = "# A\n\n### B\n\nTesto B\n\n##### C\n\nTesto C\n"
    result, stats = normalize_hierarchy(md)
    assert stats["n_level_jumps_repaired"] == 2
    assert "## B" in result
    assert "### C" in result


def test_no_false_positives():
    md = "# A\n\nTesto.\n\n## B\n\nTesto.\n"
    result, stats = normalize_hierarchy(md)
    assert stats["n_level_jumps_repaired"] == 0
    assert stats["n_empty_headers_removed"] == 0
