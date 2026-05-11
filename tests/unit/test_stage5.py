"""Test Stage 5: hierarchy inference — numerazione, TOC, font fallback."""
from conversione._pipeline.models import Block, FontProfile
from conversione._pipeline.stage5_hierarchy import infer_hierarchy, _level_from_numbering


def _profile():
    return FontProfile(body_size=12.0, cluster_map={18.0: 1, 15.0: 2, 13.0: 3}, header_sizes=[18.0, 15.0, 13.0])


def _hblock(text, font_size=18.0, is_bold=True):
    b = Block(text, 1, (50, 100, 400, 114), font_size, "Helvetica-Bold", is_bold)
    b.block_type = "header_candidate"
    return b


def _pblock(text):
    b = Block(text, 1, (50, 120, 400, 134), 12.0, "Helvetica", False)
    b.block_type = "paragraph"
    return b


# ── Test _level_from_numbering ────────────────────────────────────────────────

def test_numbering_level1():
    assert _level_from_numbering("1. Titolo") == 1

def test_numbering_level2():
    assert _level_from_numbering("1.2 Sottotitolo") == 2

def test_numbering_level3():
    assert _level_from_numbering("1.2.3 Dettaglio") == 3

def test_numbering_deep_capped_at_3():
    assert _level_from_numbering("1.2.3.4 Troppo profondo") == 3

def test_numbering_no_match():
    assert _level_from_numbering("Testo senza numero") == 0


# ── Test infer_hierarchy con numerazione ─────────────────────────────────────

def test_numbered_sections_get_correct_levels():
    blocks = [
        _hblock("1. Introduzione", font_size=18),
        _pblock("Testo."),
        _hblock("1.1 Contesto", font_size=15),
        _pblock("Testo."),
        _hblock("1.1.1 Dettaglio", font_size=13),
        _pblock("Testo."),
        _hblock("2. Conclusioni", font_size=18),
    ]
    result = infer_hierarchy(blocks, _profile(), toc=[])
    headers = [b for b in result if b.block_type == "header_candidate"]
    assert headers[0].level == 1  # "1."
    assert headers[1].level == 2  # "1.1"
    assert headers[2].level == 3  # "1.1.1"
    assert headers[3].level == 1  # "2."


# ── Test infer_hierarchy con TOC ─────────────────────────────────────────────

def test_toc_alignment():
    toc = [[1, "Introduzione", 1], [2, "Contesto storico", 3], [1, "Conclusioni", 10]]
    blocks = [
        _hblock("Introduzione", font_size=14),
        _hblock("Contesto storico", font_size=13),
        _hblock("Conclusioni", font_size=14),
    ]
    result = infer_hierarchy(blocks, _profile(), toc=toc)
    headers = [b for b in result if b.block_type == "header_candidate"]
    assert headers[0].level == 1
    assert headers[1].level == 2
    assert headers[2].level == 1


# ── Test infer_hierarchy con font fallback ────────────────────────────────────

def test_font_fallback_no_numbering_no_toc():
    blocks = [
        _hblock("Capitolo Grande", font_size=18),
        _pblock("Testo."),
        _hblock("Sezione Media", font_size=15),
        _pblock("Testo."),
    ]
    result = infer_hierarchy(blocks, _profile(), toc=[])
    headers = [b for b in result if b.block_type == "header_candidate"]
    assert headers[0].level == 1  # 18pt → cluster level 1
    assert headers[1].level == 2  # 15pt → cluster level 2


def test_empty_cluster_map_defaults_to_2():
    profile_empty = FontProfile(body_size=12.0, cluster_map={}, header_sizes=[])
    blocks = [_hblock("Titolo qualsiasi", font_size=18)]
    result = infer_hierarchy(blocks, profile_empty, toc=[])
    assert result[0].level == 2
