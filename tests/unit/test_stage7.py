"""Test Stage 7: serializzazione Markdown."""
from conversione._pipeline.models import Block, Section
from conversione._pipeline.stage7_markdown import serialize_tree, _table_to_markdown


def _section(title, level, texts=None, children=None):
    blocks = []
    for t in (texts or []):
        b = Block(t, 1, (0,0,100,14), 12.0, "Helvetica", False, block_type="paragraph")
        blocks.append(b)
    s = Section(title=title, level=level, content=blocks, children=children or [])
    return s


def test_h1_header():
    roots = [_section("Introduzione", 1, ["Testo."])]
    md = serialize_tree(roots, {})
    assert "# Introduzione" in md
    assert "Testo." in md


def test_h2_nested():
    child = _section("Sezione 1.1", 2, ["Contenuto della sezione."])
    root  = _section("Capitolo 1", 1, [], [child])
    md = serialize_tree([root], {})
    assert "# Capitolo 1" in md
    assert "## Sezione 1.1" in md
    assert "Contenuto della sezione." in md


def test_implicit_section_no_hash():
    # Sezione implicita level=0 → nessun # header
    s = Section(title="", level=0)
    b = Block("Testo iniziale.", 1, (0,0,100,14), 12.0, "Helvetica", False)
    s.content.append(b)
    md = serialize_tree([s], {})
    assert not md.startswith("#")
    assert "Testo iniziale." in md


def test_ignore_blocks_not_serialized():
    s = Section("Titolo", 1)
    b_ignore = Block("superscript", 1, (0,0,10,10), 8.0, "Helvetica", False, block_type="ignore")
    b_para   = Block("Paragrafo valido.", 1, (0,0,100,14), 12.0, "Helvetica", False, block_type="paragraph")
    s.content.extend([b_ignore, b_para])
    md = serialize_tree([s], {})
    assert "superscript" not in md
    assert "Paragrafo valido." in md


def test_table_to_markdown():
    table = [["Nome", "Età"], ["Alice", "30"], ["Bob", "25"]]
    md = _table_to_markdown(table)
    assert "| Nome | Età |" in md
    assert "| --- | --- |" in md
    assert "| Alice | 30 |" in md


def test_no_excessive_blank_lines():
    roots = [_section("A", 1, ["p1", "p2", "p3"])]
    md = serialize_tree(roots, {})
    assert "\n\n\n" not in md
