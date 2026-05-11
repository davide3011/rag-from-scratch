"""Test Stage 3: font analysis."""
from conversione._pipeline.models import Block
from conversione._pipeline.stage3_font import build_font_profile


def _make_block(font_size, n=1):
    return [
        Block(f"testo {i}", 1, (0, i*14.0, 100, (i+1)*14.0), font_size, "Helvetica", False)
        for i in range(n)
    ]


def test_body_size_is_most_frequent():
    blocks = _make_block(12.0, 20) + _make_block(18.0, 2) + _make_block(15.0, 3)
    profile = build_font_profile(blocks)
    assert profile.body_size == 12.0


def test_header_sizes_above_body():
    blocks = _make_block(12.0, 20) + _make_block(18.0, 2) + _make_block(15.0, 3)
    profile = build_font_profile(blocks)
    assert all(s > profile.body_size for s in profile.header_sizes)


def test_cluster_map_levels():
    blocks = _make_block(12.0, 20) + _make_block(24.0, 2) + _make_block(18.0, 3) + _make_block(14.0, 4)
    profile = build_font_profile(blocks)
    # Taglia più grande deve avere livello 1
    if profile.header_sizes:
        assert profile.cluster_map[profile.header_sizes[0]] == 1


def test_empty_blocks():
    profile = build_font_profile([])
    assert profile.body_size == 11.0
    assert profile.header_sizes == []


def test_single_font_size():
    blocks = _make_block(11.0, 50)
    profile = build_font_profile(blocks)
    assert profile.body_size == 11.0
    assert profile.header_sizes == []
    assert profile.cluster_map == {}
