"""Stage 5: inferenza gerarchia — assegna livello (1-3) agli header candidate."""
import re
import unicodedata

from .models import Block, FontProfile


_NUMBERED_RE = re.compile(r"^(\d+(?:\.\d+)*)[.)\s]\s*[A-ZÀ-Ÿ]")
_MIN_NUMBERED_FOR_RULE1 = 3  # soglia per attivare Regola 1

# "Capitolo 3 Titolo" / "Chapter 5 – Titolo": sezioni numerate con la parola
# "Capitolo/Chapter" + numero intero (in senso-maiuscolo, tipicamente bold body-size).
# Se ≥3 blocchi corrispondono, vengono promossi a livello 2 come sezioni primarie.
_CHAPTER_NUM_BOLD_RE = re.compile(r"^(?:Capitolo|Chapter)\s+\d+\b", re.IGNORECASE)
_MIN_CHAPTER_NUM_FOR_PROMOTION = 3


def _normalize_title(text: str) -> str:
    """Normalizza un titolo per il confronto fuzzy con il TOC."""
    text = unicodedata.normalize("NFKC", text)
    text = text.lower().strip()
    text = re.sub(r"[^\w\s]", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _fuzzy_match(title: str, toc_map: dict[str, int], threshold: float = 0.75) -> int:
    """
    Cerca il livello TOC per un titolo con confronto fuzzy.
    Ritorna il livello trovato, o 0 se nessun match.
    """
    norm = _normalize_title(title)
    if not norm:
        return 0

    # Match esatto
    if norm in toc_map:
        return toc_map[norm]

    # Match parziale: confronta le prime parole (fino a 8)
    norm_words = norm.split()[:8]
    norm_prefix = " ".join(norm_words)

    best_score = 0.0
    best_level = 0
    for toc_norm, level in toc_map.items():
        toc_words = toc_norm.split()[:8]
        toc_prefix = " ".join(toc_words)
        # Calcola sovrapposizione su caratteri del prefisso più corto
        shorter = min(len(norm_prefix), len(toc_prefix))
        if shorter == 0:
            continue
        matches = sum(
            1 for a, b in zip(norm_prefix, toc_prefix) if a == b
        )
        score = matches / shorter
        if score > best_score:
            best_score = score
            best_level = level

    return best_level if best_score >= threshold else 0


def _level_from_numbering(text: str) -> int:
    """Inferisce il livello dall'numerazione gerarchica: "1." → 1, "1.2" → 2, ecc."""
    m = _NUMBERED_RE.match(text.strip())
    if not m:
        return 0
    dots = m.group(1).count(".")
    return min(dots + 1, 3)


def _level_from_font(font_size: float, cluster_map: dict[float, int]) -> int:
    """Cerca il livello più vicino nel cluster_map in base alla font_size."""
    if not cluster_map:
        return 2  # fallback: tutti H2
    rounded = round(font_size, 1)
    if rounded in cluster_map:
        return cluster_map[rounded]
    # Cerca il cluster più vicino
    best = min(cluster_map.keys(), key=lambda s: abs(s - rounded))
    return cluster_map[best]


def infer_hierarchy(
    blocks: list[Block],
    profile: FontProfile,
    toc: list,
) -> list[Block]:
    """
    Assegna block.level ad ogni header_candidate secondo la priorità:
      Regola 1: numerazione gerarchica (≥3 candidati numerati)
      Regola 2: allineamento TOC (se TOC non vuoto)
      Regola 3: font size clustering (fallback)
    """
    candidates = [b for b in blocks if b.block_type == "header_candidate"]
    if not candidates:
        return blocks

    # ── Regola 1: numerazione ──────────────────────────────────────────────────
    numbered = [b for b in candidates if _NUMBERED_RE.match(b.text.strip())]
    use_numbering = len(numbered) >= _MIN_NUMBERED_FOR_RULE1

    # ── Regola 2: costruisci mappa TOC ────────────────────────────────────────
    toc_map: dict[str, int] = {}
    for entry in toc:
        if len(entry) >= 3:
            level, title, _ = entry[0], entry[1], entry[2]
            norm = _normalize_title(str(title))
            if norm:
                toc_map[norm] = min(int(level), 3)
    use_toc = bool(toc_map)

    # ── Assegna livelli ───────────────────────────────────────────────────────
    for block in candidates:
        text = block.text.strip()
        level = 0

        if use_numbering and _NUMBERED_RE.match(text):
            level = _level_from_numbering(text)
        elif use_numbering:
            # Documento numerato ma questo candidato non ha numero →
            # usa font size come hint secondario, poi fallback a 2
            level = _level_from_font(block.font_size, profile.cluster_map) or 2
        elif use_toc:
            level = _fuzzy_match(text, toc_map)
            if level == 0:
                level = _level_from_font(block.font_size, profile.cluster_map) or 2
        else:
            level = _level_from_font(block.font_size, profile.cluster_map) or 2

        block.level = max(1, min(level, 3))

    # ── Post-correzione: "Capitolo/Chapter N" bold → sezioni primarie (L2) ────
    # Quando il documento usa "Capitolo N" bold a body-size (senza font distinto
    # per i titoli), il font clustering assegna L3 perché la dimensione è sotto
    # tutti i cluster. Con ≥3 capitoli numerati, li promuoviamo a L2.
    if not use_toc and not use_numbering:
        chapter_bold = [
            b for b in candidates
            if b.is_bold and _CHAPTER_NUM_BOLD_RE.match(b.text.strip()) and b.level > 2
        ]
        if len(chapter_bold) >= _MIN_CHAPTER_NUM_FOR_PROMOTION:
            for b in chapter_bold:
                b.level = 2

    return blocks
