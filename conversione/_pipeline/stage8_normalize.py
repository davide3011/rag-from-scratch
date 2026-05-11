"""Stage 8: normalizzazione gerarchia Markdown — ripara salti livello, header vuoti, duplicati."""
import re
import unicodedata


_HEADER_RE = re.compile(r"^(#{1,6})\s+(.+)$")

# Conversione encoding LaTeX accenti italiani estratti da PDF TeX-compilati
# backtick + vocale → accento grave;  ´ + vocale → accento acuto
_GRAVE = {'a': 'à', 'e': 'è', 'i': 'ì', 'o': 'ò', 'u': 'ù', 'ı': 'ì',
          'A': 'À', 'E': 'È', 'I': 'Ì', 'O': 'Ò', 'U': 'Ù'}
_ACUTE = {'a': 'á', 'e': 'é', 'i': 'í', 'o': 'ó', 'u': 'ú',
          'A': 'Á', 'E': 'É', 'I': 'Í', 'O': 'Ó', 'U': 'Ú'}


def _fix_latex_accents(text: str) -> str:
    """Converte encoding LaTeX degli accenti: \`e→è, ´e→é, ecc."""
    text = re.sub(r'`([aeiouAEIOUı])', lambda m: _GRAVE.get(m.group(1), m.group(0)), text)
    text = re.sub(r'´([aeiouAEIOU])',  lambda m: _ACUTE.get(m.group(1), m.group(0)), text)
    # Encoding font: "1'" → "l'" (glifo 'l' letto come cifra '1' prima di apostrofo)
    text = re.sub(r"\b1'([a-zA-ZÀ-ÿ])", r"l'\1", text)
    return text


# Sillabazione TeX/PDF: "evi- tare" → "evitare" (trattino-spazio tra due frammenti)
_HYPHEN_SPACE_RE = re.compile(r'([a-zà-ÿ])- ([a-zà-ÿ])')

# Bold markup dentro header: ## **Titolo** → ## Titolo
_HEADER_BOLD_RE = re.compile(r'^(#{1,6})\s+\*\*(.+?)\*\*\s*$', re.MULTILINE)

# Pattern header numerato senza punto: "### 5 Titolo" → "### 5. Titolo"
_HDR_NUM_NO_DOT_RE = re.compile(r'^(#{1,6})\s+(\d{1,3})\s+(.+)$')

# Figura/Tabella come header (caption di layout finito nei blocchi strutturali)
_FIGURE_CAPTION_RE = re.compile(
    r'^(Figura|Figure|Fig\.|Tabella|Table|Tab\.)\s+\d', re.IGNORECASE
)
# Numerale romano usato come marcatore di sezione: I, II, IV, VII, XXIII, ecc.
_ROMAN_NUMERAL_RE = re.compile(r'^[IVXLCDM]+\.?$', re.IGNORECASE)


def _sentence_case(s: str) -> str:
    if not s:
        return s
    low = s.lower()
    return low[0].upper() + low[1:]


def _is_garbage_header(content: str) -> bool:
    """Rileva header privi di significato strutturale."""
    stripped = content.strip()

    # Simbolo § — marcatore di sezione valido anche se solo numerico/romano
    if stripped.startswith("§"):
        return False

    if stripped.startswith("..."):
        return True

    # Testo che termina con parentesi aperta → testo troncato, non un titolo valido
    if stripped.endswith("("):
        return True

    # Testo con caratteri PUA (Symbol/Wingdings font): formula o simbolo matematico
    if re.search(r'[-]', stripped):
        return True

    # Testo che inizia con [ → notazione matematica/vettoriale
    if stripped.startswith("["):
        return True

    # Header troppo breve (≤4 caratteri non-spazio) → formula, variabile o simbolo isolato
    if len(stripped.replace(" ", "")) <= 4 and not _ROMAN_NUMERAL_RE.match(stripped):
        return True

    # Nessuna sequenza di ≥2 lettere → pura punteggiatura/numero
    if not re.search(r'[A-Za-zÀ-ÿ]{2,}', stripped):
        return True

    # Header di 1-4 lettere (es. "(a)", "x") — ma non numerali romani di sezione
    if re.fullmatch(r'\(?\s*[A-Za-z]{1,4}\s*\)?', stripped):
        if not _ROMAN_NUMERAL_RE.match(stripped.strip("(). ")):
            return True

    # Equazione breve come header: "x = y", "f(x) ≤"
    if re.match(r'^[A-Za-zÀ-ÿ_]{1,3}\s*[=<>≤≥]', stripped):
        return True

    # Caption di figura o tabella estratta come header
    if _FIGURE_CAPTION_RE.match(stripped):
        return True

    # Header che inizia con lettera minuscola e testo lungo: frammento corpo
    first_alpha = next((c for c in content if c.isalpha()), None)
    if first_alpha and first_alpha.islower() and len(content) > 40:
        return True

    return False


def _header_level(line: str) -> int:
    m = _HEADER_RE.match(line)
    return len(m.group(1)) if m else 0


def _norm_title(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).lower().strip()
    return re.sub(r"\s+", " ", text)


def normalize_hierarchy(text: str) -> tuple[str, dict]:
    """
    Ripara il Markdown prodotto da Stage 7 in più passate:

    Pass 0   — Accenti LaTeX (encoding PDF TeX-compilati)
    Pass 0.5 — Sillabazione "word- word" (artefatto TeX/PDF)
    Pass 1   — Bold dentro header: ## **T** → ## T
    Pass 1.5 — Header spazzatura rimossi PRIMA del repair (caption figure, equazioni, simboli)
               Questo evita che simboli chimici/matematici H1/H2 alterino il repair dei salti.
    Pass 2   — Salti di livello: # A → #### B diventa # A → ## B
    Pass 3   — Duplicati consecutivi: header identici adiacenti collassati
    Pass 4   — Header vuoti senza contenuto né sezioni figlio rimossi
    Pass 5   — Running-header prefisso del successivo (es. "§ 4" prima di "§ 4. Titolo")
    Pass 6   — ALLCAPS → sentence case (≥4 lettere tutte maiuscole)
    Pass 7   — Demote # → ## se il documento ha ≥5 header H1
    Pass 8   — Clamp H4+ → H3; normalizza "### 5 Titolo" → "### 5. Titolo"

    Ritorna (testo_riparato, stats_dict).
    """
    lines = text.split("\n")
    stats = {
        "n_level_jumps_repaired": 0,
        "n_empty_headers_removed": 0,
        "n_duplicate_headers_removed": 0,
        "n_hyphenations_repaired": 0,
        "n_bold_in_headers_removed": 0,
        "n_allcaps_headers_normalized": 0,
        "n_h1_demoted": 0,
        "n_garbage_headers_removed": 0,
        "n_headers_clamped": 0,
    }

    # ── Pass 0: correggi encoding accenti italiani LaTeX ──────────────────────
    lines = [_fix_latex_accents(l) for l in lines]

    # ── Pass 0.5: ripara sillabazione "word- word" nei paragrafi ──────────────
    repaired_lines: list[str] = []
    for line in lines:
        if not _HEADER_RE.match(line):
            new_line, n = _HYPHEN_SPACE_RE.subn(r'\1\2', line)
            stats["n_hyphenations_repaired"] += n
            repaired_lines.append(new_line)
        else:
            repaired_lines.append(line)
    lines = repaired_lines

    # ── Pass 1: rimuovi bold markup dentro header ─────────────────────────────
    no_bold: list[str] = []
    for line in lines:
        new_line, n = _HEADER_BOLD_RE.subn(r'\1 \2', line)
        stats["n_bold_in_headers_removed"] += n
        no_bold.append(new_line)
    lines = no_bold

    # ── Pass 1.5: rimuovi header spazzatura PRIMA del repair ──────────────────
    # I simboli chimici/matematici estratti a font grande (H1/H2) alterano il
    # repair dei salti di livello se rimossi solo dopo. Rimuovendoli prima, i
    # capitoli reali ricevono il livello corretto senza distorsioni.
    no_garbage_pre: list[str] = []
    for line in lines:
        m = _HEADER_RE.match(line)
        if m and _is_garbage_header(m.group(2)):
            stats["n_garbage_headers_removed"] += 1
            continue
        no_garbage_pre.append(line)
    lines = no_garbage_pre

    # ── Pass 2: ripara salti di livello ───────────────────────────────────────
    repaired: list[str] = []
    last_level = 0
    for line in lines:
        m = _HEADER_RE.match(line)
        if m:
            hashes, title = m.group(1), m.group(2)
            level = len(hashes)
            if last_level > 0 and level > last_level + 1:
                new_level = last_level + 1
                line = "#" * new_level + " " + title
                stats["n_level_jumps_repaired"] += 1
                level = new_level
            last_level = level
        repaired.append(line)

    # ── Pass 3: rimuovi duplicati consecutivi ─────────────────────────────────
    no_dup: list[str] = []
    last_header_norm: str | None = None
    for line in repaired:
        m = _HEADER_RE.match(line)
        if m:
            norm = _norm_title(m.group(2))
            if norm == last_header_norm:
                stats["n_duplicate_headers_removed"] += 1
                continue
            last_header_norm = norm
        else:
            if line.strip():
                last_header_norm = None  # reset su contenuto reale
        no_dup.append(line)

    # ── Pass 4: rimuovi header vuoti (nessun contenuto E nessuna sezione figlia) ──
    no_empty: list[str] = []
    i = 0
    while i < len(no_dup):
        line = no_dup[i]
        m = _HEADER_RE.match(line)
        if m:
            cur_level = len(m.group(1))
            j = i + 1
            has_content = False
            next_level: int | None = None
            while j < len(no_dup):
                ahead = no_dup[j]
                m2 = _HEADER_RE.match(ahead)
                if m2:
                    next_level = len(m2.group(1))
                    break
                if ahead.strip():
                    has_content = True
                    break
                j += 1
            is_empty     = not has_content and j < len(no_dup)
            is_container = next_level is not None and next_level > cur_level
            if is_empty and not is_container:
                stats["n_empty_headers_removed"] += 1
                i += 1
                continue
        no_empty.append(line)
        i += 1

    # ── Pass 5: rimuovi running-header prefisso del successivo ────────────────
    # Es. "§ 4" immediatamente seguito (≤3 righe di contenuto) da "§ 4. Titolo reale".
    no_prefix: list[str] = []
    i = 0
    while i < len(no_empty):
        line = no_empty[i]
        m = _HEADER_RE.match(line)
        if m:
            cur_norm = _norm_title(m.group(2))
            if cur_norm:
                j = i + 1
                non_blank = 0
                next_header_norm: str | None = None
                while j < len(no_empty) and non_blank <= 3:
                    ahead = no_empty[j]
                    m2 = _HEADER_RE.match(ahead)
                    if m2:
                        next_header_norm = _norm_title(m2.group(2))
                        break
                    if ahead.strip():
                        non_blank += 1
                    j += 1
                if (
                    next_header_norm is not None
                    and len(cur_norm) < len(next_header_norm)
                    and next_header_norm.startswith(cur_norm)
                ):
                    stats["n_duplicate_headers_removed"] += 1
                    i += 1
                    continue
        no_prefix.append(line)
        i += 1
    lines = no_prefix

    # ── Pass 6: ALLCAPS → sentence case ───────────────────────────────────────
    # Solo header con ≥4 lettere tutte maiuscole; preserva prefissi numerici/simbolici.
    normalized: list[str] = []
    for line in lines:
        m = _HEADER_RE.match(line)
        if m:
            hashes, content = m.group(1), m.group(2).strip()
            letters = [c for c in content if c.isalpha()]
            if len(letters) >= 4 and all(c.isupper() for c in letters):
                # Preserva prefisso numerico/simbolico (§, numeri, punteggiatura)
                prefix_m = re.match(r'^([§\d\s\.\)\(\-]+\s+)', content)
                if prefix_m:
                    prefix = prefix_m.group(1)
                    rest = content[len(prefix):]
                    if rest:
                        line = f"{hashes} {prefix}{_sentence_case(rest)}"
                else:
                    line = f"{hashes} {_sentence_case(content)}"
                stats["n_allcaps_headers_normalized"] += 1
        normalized.append(line)
    lines = normalized

    # ── Pass 7: demote # → ## se il documento ha ≥5 header H1 ───────────────
    # Documenti con H1 come sezione principale (non come titolo unico) producono
    # una gerarchia piatta ## → ### senza livello intermedio.
    # Quando si abbassa di un livello, il cascade è totale: H1→H2, H2→H3, H3→H3
    # (clamp: non si scende sotto H3). Questo preserva la gerarchia relativa.
    h1_count = sum(1 for l in lines if re.match(r'^# [A-Za-zÀ-ÿ§\d]', l))
    if h1_count >= 5:
        demoted: list[str] = []
        for line in lines:
            m = _HEADER_RE.match(line)
            if m:
                level = len(m.group(1))
                if level == 1:
                    line = f"## {m.group(2)}"
                    stats["n_h1_demoted"] += 1
                elif level == 2:
                    line = f"### {m.group(2)}"
                    stats["n_h1_demoted"] += 1
                # level 3 resta a 3 (clamp)
            demoted.append(line)
        lines = demoted

    clamped: list[str] = []
    for line in lines:
        m = _HEADER_RE.match(line)
        if m:
            level = len(m.group(1))
            content = m.group(2)
            if level > 3:
                line = f"### {content}"
                stats["n_headers_clamped"] += 1
            else:
                # "### 5 Titolo" → "### 5. Titolo" (numerazione senza punto separatore)
                nm = _HDR_NUM_NO_DOT_RE.match(line)
                if nm and len(nm.group(1)) == 3:
                    line = f"{nm.group(1)} {nm.group(2)}. {nm.group(3)}"
        clamped.append(line)
    lines = clamped

    result = "\n".join(lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result, stats
