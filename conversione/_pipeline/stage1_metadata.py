"""Stage 1: estrazione raw span da PDF con PyMuPDF + metadati documento."""
from pathlib import Path

import fitz  # PyMuPDF

from .models import Block


_BOLD_FONT_KEYWORDS = ("bold", "heavy", "black", "demi", "semibold")

# Mappa PUA (U+F000–U+F0FF) → Unicode per font Symbol e font math LaTeX.
# Le chiavi sono caratteri nel range PUA come estratti da PyMuPDF.
_SYMBOL_PUA_MAP: dict[str, str] = {
    '': ' ',  '': '!',  '': '∀',  '': '#',
    '': '∃',  '': '%',  '': '&',  '': '∋',
    '': '(',  '': ')',  '': '∗',  '': '+',
    '': ',',  '': '−',  '': '.',  '': '/',
    '': '0',  '': '1',  '': '2',  '': '3',
    '': '4',  '': '5',  '': '6',  '': '7',
    '': '8',  '': '9',  '': ':',  '': ';',
    '': '<',  '': '=',  '': '>',  '': '?',
    '': '≅',  '': 'Α',  '': 'Β',  '': 'Χ',
    '': 'Δ',  '': 'Ε',  '': 'Φ',  '': 'Γ',
    '': 'Η',  '': 'Ι',  '': 'ϑ',  '': 'Κ',
    '': 'Λ',  '': 'Μ',  '': 'Ν',  '': 'Ο',
    '': 'Π',  '': 'Θ',  '': 'Ρ',  '': 'Σ',
    '': 'Τ',  '': 'Υ',  '': 'ς',  '': 'Ω',
    '': 'Ξ',  '': 'Ψ',  '': 'Ζ',  '': '[',
    '': '∴',  '': ']',  '': '⊥',  '': '_',
    '': 'α',  '': 'β',  '': 'χ',  '': 'δ',
    '': 'ε',  '': 'φ',  '': 'γ',  '': 'η',
    '': 'ι',  '': 'ϕ',  '': 'κ',  '': 'λ',
    '': 'μ',  '': 'ν',  '': 'ο',  '': 'π',
    '': 'θ',  '': 'ρ',  '': 'σ',  '': 'τ',
    '': 'υ',  '': 'ϖ',  '': 'ω',  '': 'ξ',
    '': 'ψ',  '': 'ζ',  '': '{',  '': '|',
    '': '}',  '': '∼',
    '': 'ϒ',  '': '′',  '': '≤',  '': '⁄',
    '': '∞',  '': 'ƒ',  '': '♣',  '': '♦',
    '': '♥',  '': '♠',  '': '↔',  '': '←',
    '': '↑',  '': '→',  '': '↓',
    '': '°',  '': '±',  '': '″',  '': '≥',
    '': '×',  '': '∝',  '': '∂',  '': '•',
    '': '÷',  '': '≠',  '': '≡',  '': '≈',
    '': '…',  '': '|',  '': '–',
    '': 'ℵ',  '': 'ℑ',  '': 'ℜ',  '': '℘',
    '': '⊗',  '': '⊕',  '': '∅',  '': '∩',
    '': '∪',  '': '⊃',  '': '⊇',  '': '⊄',
    '': '⊂',  '': '⊆',  '': '∈',  '': '∉',
    '': '∠',  '': '∇',  '': '∏',  '': '©',
    '': '™',  '': '∏',  '': '√',  '': '⋅',
    '': '¬',  '': '∧',  '': '∨',
    '': '◊',  '': '⟨',  '': '∑',
    '': '⟩',  '': '∫',  '': '⌠',  '': '⌡',
}

# Font che tipicamente contengono caratteri PUA math (LaTeX e Symbol)
_MATH_FONT_KEYWORDS = ("symbol", "cmmi", "cmsy", "msam", "msbm", "eurm", "cmex", "math")


def _clean_pua(text: str) -> str:
    """
    Applica la mappatura PUA→Unicode a TUTTI i testi estratti.
    Converte i caratteri nel range U+F000–U+F0FF usando _SYMBOL_PUA_MAP;
    i caratteri PUA non mappati vengono rimossi (sostituiti con stringa vuota).
    """
    result = []
    for ch in text:
        cp = ord(ch)
        if 0xF000 <= cp <= 0xF0FF:
            mapped = _SYMBOL_PUA_MAP.get(ch)
            if mapped is not None:
                result.append(mapped)
            # carattere PUA non mappato → scarta (artefatto illeggibile)
        else:
            result.append(ch)
    return ''.join(result)


def _is_bold_span(span: dict) -> bool:
    if span["flags"] & 16:
        return True
    return any(kw in span["font"].lower() for kw in _BOLD_FONT_KEYWORDS)


def _extract_page_blocks(page: fitz.Page, page_num: int) -> list[Block]:
    page_dict = page.get_text("dict")
    blocks: list[Block] = []
    prev_y1 = 0.0

    for raw_block in page_dict["blocks"]:
        if raw_block.get("type") != 0:  # ignora blocchi immagine
            continue

        for line in raw_block.get("lines", []):
            spans = line.get("spans", [])
            if not spans:
                continue

            # Aggrega span della stessa riga con stesso font+size in un Block
            groups: list[list[dict]] = []
            current: list[dict] = []
            for sp in spans:
                if not current:
                    current.append(sp)
                elif (
                    round(sp["size"], 1) == round(current[0]["size"], 1)
                    and sp["font"] == current[0]["font"]
                ):
                    current.append(sp)
                else:
                    groups.append(current)
                    current = [sp]
            if current:
                groups.append(current)

            for group in groups:
                text = _clean_pua("".join(s["text"] for s in group).strip())
                if not text:
                    continue

                first = group[0]
                bbox = (
                    min(s["bbox"][0] for s in group),
                    min(s["bbox"][1] for s in group),
                    max(s["bbox"][2] for s in group),
                    max(s["bbox"][3] for s in group),
                )
                y0 = bbox[1]
                space_before = max(0.0, y0 - prev_y1)

                is_bold = _is_bold_span(first)
                font_size = round(first["size"], 2)

                # Superscript (flags & 1) → ignore provvisorio
                block_type = "ignore" if (first["flags"] & 1) else "paragraph"

                block = Block(
                    text=text,
                    page=page_num,
                    bbox=bbox,
                    font_size=font_size,
                    font_name=first["font"],
                    is_bold=is_bold,
                    block_type=block_type,
                    space_before=space_before,
                    origin_spans=group,
                )
                blocks.append(block)
                prev_y1 = bbox[3]

    return blocks


def extract_raw_data(pdf_path: Path) -> tuple[list[Block], dict]:
    """
    Apre il PDF con PyMuPDF ed estrae tutti i Block + metadati documento.

    Ritorna:
        blocks   — lista di Block ordinati per pagina (poi per y0/x0 in stage2)
        doc_meta — dict con: toc, page_count, page_dimensions, title, author, year
    """
    doc = fitz.open(str(pdf_path))

    toc = doc.get_toc()  # [(level, title, page), ...]
    page_count = len(doc)
    page_dimensions = [(p.rect.width, p.rect.height) for p in doc]

    raw_meta = doc.metadata or {}

    import re
    year = ""
    creation = raw_meta.get("creationDate", "")
    m = re.match(r"D:(\d{4})", creation)
    if m:
        year = m.group(1)

    doc_meta = {
        "toc": toc,
        "page_count": page_count,
        "page_dimensions": page_dimensions,
        "title": (raw_meta.get("title") or "").strip(),
        "author": (raw_meta.get("author") or "").strip(),
        "year": year,
    }

    all_blocks: list[Block] = []
    for page_num, page in enumerate(doc, start=1):
        page_blocks = _extract_page_blocks(page, page_num)
        all_blocks.extend(page_blocks)

    doc.close()
    return all_blocks, doc_meta


def extract_raw_data_with_pdfplumber_fallback(pdf_path: Path) -> tuple[list[Block], dict]:
    """
    Estrae i Block con PyMuPDF; per le pagine dove il testo è < 100 caratteri
    (ma la pagina non è blank), usa pdfplumber come fallback e aggiunge un
    Block "paragraph" sintetico con il testo alternativo.

    La funzione `extract_raw_data` originale rimane invariata.
    """
    all_blocks, doc_meta = extract_raw_data(pdf_path)

    # Raggruppa i blocchi per pagina per misurare quante parole ci sono
    from collections import defaultdict
    blocks_by_page: dict[int, list[Block]] = defaultdict(list)
    for b in all_blocks:
        blocks_by_page[b.page].append(b)

    page_count = doc_meta["page_count"]
    sparse_pages = []
    for page_num in range(1, page_count + 1):
        page_blocks = blocks_by_page.get(page_num, [])
        total_chars = sum(len(b.text) for b in page_blocks if b.block_type != "ignore")
        if total_chars < 100:
            sparse_pages.append(page_num)

    if not sparse_pages:
        return all_blocks, doc_meta

    try:
        import pdfplumber
    except ImportError:
        return all_blocks, doc_meta

    try:
        with pdfplumber.open(str(pdf_path)) as pdf:
            for page_num in sparse_pages:
                page_idx = page_num - 1
                if page_idx >= len(pdf.pages):
                    continue
                page = pdf.pages[page_idx]
                text = page.extract_text() or ""
                text = text.strip()
                if not text or len(text) < 20:
                    continue  # pagina davvero vuota

                # Costruisci un Block sintetico per il testo fallback
                w = page.width or 612
                h = page.height or 792
                fallback_block = Block(
                    text=_clean_pua(text),
                    page=page_num,
                    bbox=(0.0, 0.0, float(w), float(h)),
                    font_size=10.0,
                    font_name="pdfplumber-fallback",
                    is_bold=False,
                    block_type="paragraph",
                    space_before=0.0,
                    origin_spans=[],
                )
                all_blocks.append(fallback_block)
    except Exception:
        pass  # se pdfplumber fallisce, usa i block di PyMuPDF già presenti

    # Riordina per pagina (i fallback sono stati appesi in coda)
    all_blocks.sort(key=lambda b: (b.page, b.bbox[1], b.bbox[0]))
    return all_blocks, doc_meta
