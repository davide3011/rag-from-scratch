"""Stage 3: analisi font — rileva body size e cluster header per documento."""
from collections import Counter

from .models import Block, FontProfile


def build_font_profile(blocks: list[Block]) -> FontProfile:
    """
    Determina body_size (mode dei font size) e costruisce cluster_map
    per i livelli header (1=H1, 2=H2, 3=H3), inferiti dinamicamente.
    """
    sizes = [
        round(b.font_size, 1)
        for b in blocks
        if b.block_type != "ignore"
    ]
    if not sizes:
        return FontProfile(body_size=11.0, cluster_map={}, header_sizes=[])

    counter = Counter(sizes)
    total = sum(counter.values())

    # Body size = font size più frequente
    body_size = counter.most_common(1)[0][0]

    # Candidati header: size > body + 1pt, frequenza < 30% del totale
    raw_candidates = sorted(
        {
            s for s, c in counter.items()
            if s > body_size + 1.0 and c / total < 0.30
        },
        reverse=True,
    )

    # Collassa cluster entro ±0.5pt
    collapsed: list[float] = []
    for s in raw_candidates:
        if collapsed and abs(s - collapsed[-1]) <= 0.5:
            continue  # appartiene al cluster precedente (già più grande)
        collapsed.append(s)

    header_sizes = collapsed[:3]  # max 3 livelli

    # cluster_map: size arrotondato → livello (1=grande, 2=medio, 3=piccolo)
    cluster_map: dict[float, int] = {}
    for i, s in enumerate(header_sizes, start=1):
        cluster_map[s] = i

    return FontProfile(
        body_size=body_size,
        cluster_map=cluster_map,
        header_sizes=header_sizes,
    )
