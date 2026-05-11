"""Stage 2: analisi layout — reading order, multi-colonna, merge header multi-riga."""
from collections import Counter

from .models import Block


_RECURRING_MIN_OCCURRENCES = 3
_RECURRING_MAX_LEN = 100
_RECURRING_PAGE_RATIO = 0.05  # soglia minima: ≥5% delle pagine del documento


def _mark_recurring_lines(blocks: list[Block]) -> list[Block]:
    """
    Segna come 'ignore' i blocchi con testo breve che compaiono molte volte
    nel documento — tipicamente header/footer di pagina ripetuti.

    La soglia scala con la lunghezza del documento: max(3, page_count * 5%)
    per evitare di marcare come ricorrenti titoli di sezione che appaiono
    poche volte in documenti lunghi con struttura a parti (es. I/II/III).
    """
    if not blocks:
        return blocks
    page_count = max(b.page for b in blocks)
    threshold = max(_RECURRING_MIN_OCCURRENCES, int(page_count * _RECURRING_PAGE_RATIO))

    counts = Counter(
        b.text.strip()
        for b in blocks
        if 3 < len(b.text.strip()) < _RECURRING_MAX_LEN
    )
    recurring = {t for t, n in counts.items() if n >= threshold}
    if not recurring:
        return blocks
    for b in blocks:
        if b.text.strip() in recurring:
            b.block_type = "ignore"
    return blocks


_COLUMN_GAP_RATIO   = 0.15   # gap orizzontale minimo per rilevare colonne (% page_width)
_COLUMN_THRESHOLD   = 0.40   # % blocchi per lato per dichiarare layout multi-colonna
_MULTILINE_X_TOL    = 5.0    # tolleranza px per allineamento x0 di righe consecutive (testo a sx)
_MULTILINE_CX_TOL   = 20.0   # tolleranza px per allineamento centro di righe centrate


def _detect_columns(blocks: list[Block], page_width: float) -> int:
    """Ritorna 1 (singola colonna) o 2 (doppia colonna)."""
    if not blocks or page_width <= 0:
        return 1
    mid = page_width * 0.5
    left  = sum(1 for b in blocks if b.x0 < mid)
    right = sum(1 for b in blocks if b.x0 >= mid)
    total = left + right
    if total == 0:
        return 1
    if (left / total >= _COLUMN_THRESHOLD) and (right / total >= _COLUMN_THRESHOLD):
        return 2
    return 1


def _reorder_two_columns(blocks: list[Block], page_width: float) -> list[Block]:
    """Riordina blocchi in layout a due colonne: prima col. sinistra, poi destra."""
    mid = page_width * 0.5
    left  = sorted([b for b in blocks if b.x0 < mid],  key=lambda b: b.y0)
    right = sorted([b for b in blocks if b.x0 >= mid], key=lambda b: b.y0)
    return left + right


def _merge_multiline_headers(blocks: list[Block]) -> list[Block]:
    """
    Unifica coppie di block consecutivi che formano un header multi-riga:
    stesso font_size, stesso x0 (±5px), gap verticale < 1.5×font_size.
    """
    if not blocks:
        return blocks
    result: list[Block] = []
    i = 0
    while i < len(blocks):
        cur = blocks[i]
        if i + 1 < len(blocks):
            nxt = blocks[i + 1]
            same_size  = round(cur.font_size, 1) == round(nxt.font_size, 1)
            same_page  = cur.page == nxt.page
            same_x     = abs(cur.x0 - nxt.x0) <= _MULTILINE_X_TOL
            # Titoli centrati: larghezze diverse → x0 diversi; verifica il centro invece
            cur_cx     = (cur.x0 + cur.x1) / 2
            nxt_cx     = (nxt.x0 + nxt.x1) / 2
            same_cx    = abs(cur_cx - nxt_cx) <= _MULTILINE_CX_TOL
            aligned    = same_x or same_cx
            gap        = nxt.y0 - cur.y1
            # gap >= -3pt: le bbox di righe consecutive possono sovrapporsi leggermente
            # per font a tight-leading; -3pt esclude cross-column merge (gap ≈ -800pt)
            small_gap  = -3 <= gap < 1.5 * cur.font_size
            both_short = len(cur.text) < 120 and len(nxt.text) < 120
            # Non fondere blocco corpo testuale con titolo: il testo di corpo termina
            # con ! o ? e contiene minuscole (fine frase), mentre il titolo è ALLCAPS/breve.
            cur_stripped = cur.text.strip()
            body_sentence_end = (
                cur_stripped.endswith(("!", "?"))
                and any(c.islower() for c in cur_stripped)
            )
            if same_size and same_page and aligned and small_gap and both_short and not body_sentence_end:
                merged = Block(
                    text=cur.text + " " + nxt.text,
                    page=cur.page,
                    bbox=(cur.x0, cur.y0, max(cur.x1, nxt.x1), nxt.y1),
                    font_size=cur.font_size,
                    font_name=cur.font_name,
                    is_bold=cur.is_bold or nxt.is_bold,
                    block_type=cur.block_type,
                    space_before=cur.space_before,
                    origin_spans=cur.origin_spans + nxt.origin_spans,
                )
                result.append(merged)
                i += 2
                continue

        result.append(cur)
        i += 1
    return result


def _recompute_space_before(blocks: list[Block]) -> list[Block]:
    """Ricalcola space_before dopo eventuali riordinamenti.

    Salto di pagina: usa b.y0 come stima del gap dalla cima della nuova pagina
    (minimo 50pt) in modo che il primo blocco di ogni pagina ottenga il space_signal
    anche quando si trova subito dopo un page break (coordinate y azzerano tra pagine).
    """
    for i, b in enumerate(blocks):
        if i == 0:
            b.space_before = 0.0
        elif b.page != blocks[i - 1].page:
            b.space_before = max(b.y0, 50.0)
        else:
            b.space_before = max(0.0, b.y0 - blocks[i - 1].y1)
    return blocks


def analyze_layout(raw_blocks: list[Block], doc_meta: dict) -> list[Block]:
    """
    Organizza i Block estratti in Stage 1 in reading order corretto.

    1. Raggruppa per pagina.
    2. Rileva layout multi-colonna → riordina.
    3. Ordina ogni pagina per (y0, x0).
    4. Merge header multi-riga.
    5. Ricalcola space_before.
    """
    if not raw_blocks:
        return []

    page_dimensions = doc_meta.get("page_dimensions", [])

    # Raggruppa per pagina
    pages: dict[int, list[Block]] = {}
    for b in raw_blocks:
        pages.setdefault(b.page, []).append(b)

    ordered: list[Block] = []
    for page_num in sorted(pages):
        page_blocks = pages[page_num]
        page_idx = page_num - 1
        page_width = page_dimensions[page_idx][0] if page_idx < len(page_dimensions) else 595.0

        # Ordina per (y0, x0) prima della rilevazione colonne
        page_blocks.sort(key=lambda b: (b.y0, b.x0))

        n_cols = _detect_columns(page_blocks, page_width)
        if n_cols == 2:
            page_blocks = _reorder_two_columns(page_blocks, page_width)

        ordered.extend(page_blocks)

    # Merge header multi-riga
    ordered = _merge_multiline_headers(ordered)

    # Ricalcola space_before
    ordered = _recompute_space_before(ordered)

    # Segna come ignore i blocchi ricorrenti (header/footer di capitolo)
    ordered = _mark_recurring_lines(ordered)

    return ordered
