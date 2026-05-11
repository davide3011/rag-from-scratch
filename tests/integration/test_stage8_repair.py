"""Test categoria 8: riparazione automatica gerarchia rotta (todo.md Cat.8)."""
from conversione._pipeline.stage8_normalize import normalize_hierarchy


def test_cat8_invalid_hierarchy_auto_repaired():
    """
    Categoria 8 dal todo.md:
    Input:  # A \\n\\n#### B
    Atteso: # A \\n\\n## B   (salto riparato a max +1)
    """
    md_input = "# A\n\n#### B\n\nContenuto di B.\n"
    result, stats = normalize_hierarchy(md_input)

    assert "## B" in result, "#### deve diventare ## (salto +1 dal padre #)"
    assert "#### B" not in result, "Il livello originale non deve restare"
    assert stats["n_level_jumps_repaired"] >= 1


def test_multiple_jumps_all_repaired():
    """Catena di salti: # → #### → ######."""
    md_input = "# Root\n\n#### Middle\n\nTesto\n\n###### Deep\n\nTesto\n"
    result, stats = normalize_hierarchy(md_input)

    lines = [l for l in result.split("\n") if l.startswith("#")]
    levels = [len(l) - len(l.lstrip("#")) for l in lines]

    # Verifica che non ci siano salti > 1
    for i in range(1, len(levels)):
        assert levels[i] <= levels[i - 1] + 1, \
            f"Salto non riparato: {levels[i-1]} → {levels[i]}"


def test_valid_hierarchy_not_touched():
    """Gerarchia valida non deve essere modificata."""
    md_valid = "# H1\n\nTesto\n\n## H2\n\nTesto\n\n### H3\n\nTesto\n"
    result, stats = normalize_hierarchy(md_valid)
    assert stats["n_level_jumps_repaired"] == 0
    assert "# H1" in result
    assert "## H2" in result
    assert "### H3" in result
