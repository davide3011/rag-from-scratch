"""Test Stage 6: document tree reconstruction."""
import pytest
from conversione._pipeline.models import Block, Section
from conversione._pipeline.stage6_tree import build_tree


def _hblock(text, level, page=1):
    b = Block(text, page, (50, 100, 400, 114), 16.0, "Helvetica-Bold", True)
    b.block_type = "header_candidate"
    b.level = level
    return b


def _pblock(text, page=1):
    b = Block(text, page, (50, 120, 400, 134), 12.0, "Helvetica", False)
    b.block_type = "paragraph"
    return b


def test_simple_hierarchy():
    blocks = [
        _hblock("H1", 1),
        _pblock("p1"),
        _hblock("H2", 2),
        _pblock("p2"),
    ]
    roots = build_tree(blocks)
    assert len(roots) == 1
    h1 = roots[0]
    assert h1.title == "H1"
    assert h1.level == 1
    assert len(h1.content) == 1
    assert h1.content[0].text == "p1"
    assert len(h1.children) == 1
    h2 = h1.children[0]
    assert h2.title == "H2"
    assert len(h2.content) == 1


def test_two_siblings():
    blocks = [
        _hblock("Cap 1", 1),
        _pblock("testo 1"),
        _hblock("Cap 2", 1),
        _pblock("testo 2"),
    ]
    roots = build_tree(blocks)
    assert len(roots) == 2
    assert roots[0].title == "Cap 1"
    assert roots[1].title == "Cap 2"


def test_pre_header_text_gets_implicit_section():
    blocks = [
        _pblock("Testo introduttivo prima del primo header."),
        _hblock("Primo header", 1),
    ]
    roots = build_tree(blocks)
    # La sezione implicita (level=0) è la radice; contiene il testo pre-header
    # e il primo header diventa suo figlio.
    assert len(roots) == 1
    implicit = roots[0]
    assert implicit.title == ""
    assert implicit.level == 0
    assert len(implicit.content) == 1
    assert len(implicit.children) == 1
    assert implicit.children[0].title == "Primo header"


def test_deep_nesting():
    blocks = [
        _hblock("H1", 1),
        _hblock("H2", 2),
        _hblock("H3", 3),
        _pblock("testo profondo"),
    ]
    roots = build_tree(blocks)
    assert len(roots) == 1
    h1 = roots[0]
    assert len(h1.children) == 1
    h2 = h1.children[0]
    assert len(h2.children) == 1
    h3 = h2.children[0]
    assert len(h3.content) == 1


def test_ignore_blocks_skipped():
    b_ignore = Block("superscript", 1, (0,0,10,10), 8.0, "Helvetica", False, block_type="ignore")
    blocks = [
        _hblock("Titolo", 1),
        b_ignore,
        _pblock("paragrafo"),
    ]
    roots = build_tree(blocks)
    h1 = roots[0]
    # Il blocco ignore non deve essere nel content
    assert all(b.block_type != "ignore" for b in h1.content)
    assert len(h1.content) == 1
