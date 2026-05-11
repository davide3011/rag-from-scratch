"""Test Stage 4: header detection — segnali combinati."""
import pytest
from conversione._pipeline.models import Block, FontProfile
from conversione._pipeline.stage4_headers import classify_blocks


def _profile(body=12.0):
    return FontProfile(body_size=body, cluster_map={18.0: 1, 15.0: 2}, header_sizes=[18.0, 15.0])


def _block(text, font_size=12.0, is_bold=False, space_before=5.0, block_type="paragraph"):
    return Block(text, 1, (50, 100, 400, 114), font_size, "Helvetica", is_bold,
                 block_type=block_type, space_before=space_before)


def test_numbered_large_bold_short_becomes_header():
    # Tutti i segnali positivi
    b = _block("1. Introduzione", font_size=18, is_bold=True, space_before=30.0)
    classify_blocks([b], _profile())
    assert b.block_type == "header_candidate"


def test_body_text_stays_paragraph():
    b = _block("Questo è un lungo paragrafo di testo normale che non deve diventare un header.", font_size=12)
    classify_blocks([b], _profile())
    assert b.block_type == "paragraph"


def test_bold_body_text_not_header():
    # Bold ma stesso size del corpo e testo lungo → NON header (bold_signal richiede size > body+0.5)
    b = _block("Testo importante in grassetto nel corpo del documento.", font_size=12, is_bold=True)
    classify_blocks([b], _profile())
    assert b.block_type == "paragraph"


def test_article_forced_header():
    # "Art. N" → sempre header candidate
    b = _block("Art. 1423. Nullità del contratto.", font_size=12)
    classify_blocks([b], _profile())
    assert b.block_type == "header_candidate"


def test_table_preserved():
    b = _block("Colonna A | Colonna B", font_size=12, block_type="table")
    classify_blocks([b], _profile())
    assert b.block_type == "table"


def test_list_item_detection():
    b = _block("- primo elemento della lista", font_size=12)
    classify_blocks([b], _profile())
    assert b.block_type == "list_item"
