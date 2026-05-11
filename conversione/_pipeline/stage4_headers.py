"""Stage 4: classificazione blocchi — rileva header candidate con segnali combinati."""
import re

from .models import Block, FontProfile


# Numerazione gerarchica con separatore esplicito: "1.", "1.2", "1.2.3" + MAIUSCOLA.
# Non usa \s come separatore per evitare "1 La divisione..." (note a pie' di pagina).
_NUMBERED_SECTION_RE = re.compile(r"^\d+(\.\d+)*[.)]\s*[A-ZÀ-Ÿ]")
_ARTICLE_RE = re.compile(r"^Art(?:icolo|\.)\s+\d+", re.IGNORECASE)
# "CAPITOLO QUARTO." / "CHAPTER FOUR" / "CANTO XII" — keyword strutturale ALLCAPS + ordinale/numero/romano.
# Solo maiuscolo: cattura sezioni dove il font è identico al corpo (PDF letterari/accademici)
# ma lascia intatti i riferimenti in sentence-case nel corpo del testo.
_CHAPTER_WORD_RE = re.compile(
    r"^(?:CAPITOLO|CHAPTER|CANTO)\s+(?:[A-ZÀ-Ÿ][A-ZÀ-Ÿ]+|\d+|[IVXLCDM]+)\b"
)
# "Capitolo 1: TITOLO" / "Chapter 3 — ..." in sentence-case + bold.
# Cattura capitoli di PDF tecnici/didattici con body-size identico agli header.
_CHAPTER_WORD_BOLD_RE = re.compile(
    r"^(?:Capitolo|Chapter)\s+\d+\b", re.IGNORECASE
)
_PURE_NUMBERS_RE = re.compile(r"^[\d\s\-\./,]+$")   # solo numeri/punteggiatura, nessuna lettera
# Simbolo di sezione § seguito da numero o romano: "§ 1", "§ I.", "§ 12"
_SECTION_SYMBOL_RE = re.compile(r"^§\s*[\dIVXivx]")
# Dot-leader: tipici di TOC e liste figure (". . . . .")
_DOT_LEADER_RE = re.compile(r"(?:\.[ ]){3,}")
# Riferimento di pagina TOC: ", p. 42" (voce indice) — in qualsiasi posizione nel testo
# oppure multipli riferimenti pagina (liste TOC con più voci)
_TOC_PAGE_REF_RE = re.compile(r",?\s+p\.\s+\d+")
# Numerale romano minuscolo standalone: page number preliminari (i, ii, vii, xii…)
_ROMAN_PAGE_RE = re.compile(r"^x{0,3}(?:ix|iv|v?i{0,3})$")
_SHORT_LINE_THRESHOLD = 80   # caratteri
_HEADER_SCORE_THRESHOLD = 3  # punteggio minimo per diventare header_candidate


def _score_block(block: Block, body_size: float) -> int:
    score = 0
    text = block.text.strip()

    # size_signal: font_size significativamente più grande del corpo
    if block.font_size >= body_size + 1.5:
        score += 2

    # bold_signal: bold E font_size almeno pari al corpo.
    # Usa round() per evitare falsi positivi da rumore floating point del PDF
    # (es. 11.52 vs body_size 11.5 → stesso cluster, non un vero header).
    if block.is_bold and round(block.font_size, 1) > round(body_size, 1):
        score += 1

    # number_signal: numerazione gerarchica SOLO se font > corpo + 0.5pt.
    # Evita che paragrafi numerati a font-corpo (es. "1. Lo spazio non è…")
    # vengano promossi ad header per il solo fatto di iniziare con un numero.
    if _NUMBERED_SECTION_RE.match(text) and block.font_size > body_size + 0.5:
        score += 2

    # section_symbol_signal: simbolo § (tipico di trattati filosofici/giuridici).
    # Threshold body-2.5pt: cattura § a font ridotto (varianti editoriali del PDF)
    # ma esclude annotazioni marginali a 8.2pt (§9, §10 come running notes).
    if _SECTION_SYMBOL_RE.match(text) and block.font_size >= body_size - 2.5:
        score += 2

    # allcaps_signal: testo interamente maiuscolo con font ≥ corpo → titolo di parte/capitolo.
    # Threshold abbassata a >= body_size: cattura sezioni ALLCAPS nei PDF letterari
    # dove il font del titolo è identico al corpo.
    # Escluso se bold: bold+ALLCAPS a body_size indica enfasi nel testo (intestazioni di cella,
    # etichette), non un titolo di sezione strutturale.
    alpha = re.sub(r"[^a-zA-ZÀ-ÿ]", "", text)
    if (alpha and alpha == alpha.upper() and len(alpha) > 3
            and block.font_size >= body_size and not block.is_bold):
        score += 1

    # length_signal: riga breve (i titoli sono concisi)
    if len(text) < _SHORT_LINE_THRESHOLD:
        score += 1

    # space_signal: spazio verticale prima del blocco > 1.5× dimensione font
    if block.space_before > 1.5 * block.font_size:
        score += 1

    return score


def classify_blocks(blocks: list[Block], profile: FontProfile) -> list[Block]:
    """
    Assegna block_type ad ogni Block in base a segnali combinati.

    Guardie aggiuntive che impediscono la promozione a header_candidate:
    - testo puramente numerico (numeri di pagina, intervalli TOC)
    - testo che inizia con `|` (footer/intestazioni di capitolo stile tabella)
    - testo troppo corto (< 2 caratteri)
    """
    body_size = profile.body_size

    for block in blocks:
        # Non toccare classificazioni precedenti protette
        if block.block_type in ("table", "ignore"):
            continue

        text = block.text.strip()
        if not text or len(text) < 2:
            block.block_type = "ignore"
            continue

        # Guard legale: articoli di codice → sempre header candidate
        if _ARTICLE_RE.match(text):
            block.block_type = "header_candidate"
            continue

        # Guard letterario ALLCAPS: keyword strutturale + ordinale/numero/romano → sempre header candidate.
        if _CHAPTER_WORD_RE.match(text) and len(text) < _SHORT_LINE_THRESHOLD:
            block.block_type = "header_candidate"
            continue

        # Guard letterario bold: "Capitolo 1: TITOLO" bold anche al body-size → header candidate.
        if block.is_bold and _CHAPTER_WORD_BOLD_RE.match(text) and len(text) < _SHORT_LINE_THRESHOLD:
            block.block_type = "header_candidate"
            continue

        # Guard: testo puramente numerico → numero di pagina standalone, da ignorare
        if _PURE_NUMBERS_RE.match(text):
            block.block_type = "ignore"
            continue

        # Guard: numerale romano minuscolo standalone → page number preliminare (vii, xii…)
        if _ROMAN_PAGE_RE.match(text) and len(text) >= 2:
            block.block_type = "ignore"
            continue

        # Guard: dot-leader → riga TOC o lista figure, non testo del documento
        if _DOT_LEADER_RE.search(text):
            block.block_type = "ignore"
            continue

        # Guard: testo che inizia con pipe → footer/intestazione di capitolo o frammento tabella
        if text.startswith("|"):
            block.block_type = "ignore"
            continue

        # Guard: voce di indice con riferimento pagina → "§ 9. Titolo, p. 90."
        if _TOC_PAGE_REF_RE.search(text):
            block.block_type = "ignore"
            continue

        score = _score_block(block, body_size)
        if score >= _HEADER_SCORE_THRESHOLD:
            # Guard: header candidate deve iniziare con lettera maiuscola (dopo eventuali numeri/simboli).
            # Filtra frammenti LaTeX come "1 segue", "1 allora", "2) prodotto" che hanno
            # font grande ma non sono titoli di sezione.
            stripped_nums = re.sub(r"^[§\d\s\.\)\(\-]+", "", text)
            if stripped_nums and stripped_nums[0].islower():
                block.block_type = "paragraph"
            else:
                block.block_type = "header_candidate"
        else:
            # Rilevamento liste: riga che inizia con bullet o numero seguito da punto
            stripped = text.lstrip()
            if stripped.startswith(("- ", "* ", "• ", "· ")) or re.match(r"^\d+\.\s", stripped):
                block.block_type = "list_item"
            else:
                block.block_type = "paragraph"

    return blocks
