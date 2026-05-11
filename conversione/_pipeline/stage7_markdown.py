"""Stage 7: serializzazione del document tree in Markdown valido."""
import re
from pathlib import Path

from .models import Block, Section

# Pulisce artefatti finali nei titoli: " | 30", " |", " | "
# (pipe con eventuale numero di pagina — tipici footer di capitolo nei PDF)
_TITLE_TRAIL_RE = re.compile(r"\s*\|\s*\d*\s*$")

# Sezioni preliminari da omettere interamente dall'output Markdown
# (TOC, lista figure, lista tabelle — non sono contenuto RAG-utile)
_SKIP_SECTION_TITLES = {
    "indice", "indice generale", "indice analitico",
    "table of contents", "contents",
    "elenco delle figure", "lista delle figure", "list of figures",
    "elenco delle tabelle", "lista delle tabelle", "list of tables",
    "sommario",
}


_LIST_RE = re.compile(r"^(?:[-*•·]\s|\d+\.\s)")


def _split_long_title(title: str) -> tuple[str, str]:
    """
    Divide un titolo multi-frase in (titolo_breve, corpo_extra).

    Cerca il primo confine di frase ('. ' seguito da maiuscola) dopo il
    carattere 15, per non spezzare abbreviazioni brevi all'inizio del titolo.
    Ritorna (title, '') se non c'è divisione sensata o il titolo è corto.
    """
    if len(title) <= 120:
        return title, ''
    for i in range(15, len(title) - 2):
        if title[i] == '.' and title[i + 1] == ' ' and title[i + 2].isupper():
            return title[:i + 1].strip(), title[i + 2:].strip()
    return title, ''


def _serialize_block(block: Block, pdf_path: Path | None = None) -> str:
    """Serializza un singolo Block in testo Markdown."""
    if block.block_type == "ignore":
        return ""

    text = block.text.strip()
    if not text:
        return ""

    if block.block_type == "table":
        return _serialize_table(block, pdf_path)

    if block.block_type == "list_item":
        return text  # già formattato con bullet/numero

    return text  # paragraph


def _serialize_table(block: Block, pdf_path: Path | None = None) -> str:
    """
    Tenta di estrarre la tabella con pdfplumber; fallback a testo raw.
    """
    if pdf_path is not None and block.origin_spans:
        try:
            import pdfplumber
            with pdfplumber.open(str(pdf_path)) as pdf:
                page_idx = block.page - 1
                if 0 <= page_idx < len(pdf.pages):
                    page = pdf.pages[page_idx]
                    x0, y0, x1, y1 = block.bbox
                    cropped = page.crop((x0 - 2, y0 - 2, x1 + 2, y1 + 2))
                    table = cropped.extract_table()
                    if table:
                        return _table_to_markdown(table)
        except Exception:
            pass

    # Fallback: testo grezzo
    return block.text.strip()


def _table_to_markdown(table: list[list[str | None]]) -> str:
    """Converte una tabella pdfplumber in Markdown GFM."""
    if not table:
        return ""

    def _cell(c: str | None) -> str:
        return (c or "").replace("\n", " ").strip()

    rows = [[_cell(c) for c in row] for row in table]
    # Normalizza larghezza colonne
    n_cols = max(len(r) for r in rows)
    rows = [r + [""] * (n_cols - len(r)) for r in rows]

    header = rows[0]
    sep = ["---"] * n_cols
    body = rows[1:]

    lines = [
        "| " + " | ".join(header) + " |",
        "| " + " | ".join(sep)    + " |",
    ]
    for row in body:
        lines.append("| " + " | ".join(row) + " |")
    return "\n".join(lines)


def _is_para_break(block: Block) -> bool:
    """
    Restituisce True se il block inizia un nuovo paragrafo logico.
    Soglia: gap verticale > 1× font_size (≈ una riga intera di margine).
    All'interno di un paragrafo il gap è ≈ 0-4pt; tra paragrafi è ≥ font_size.
    """
    return block.space_before > block.font_size


def _serialize_section(section: Section, pdf_path: Path | None = None) -> list[str]:
    """Traversal DFS in-order: header → content → children."""
    # Salta sezioni preliminari non utili per RAG (TOC, lista figure, ecc.)
    # I FIGLI vengono comunque serializzati: se la TOC è genitore errato dei capitoli
    # reali (gerarchia piatta nel PDF), i capitoli appaiono ugualmente nel Markdown.
    if section.title.strip().lower() in _SKIP_SECTION_TITLES:
        parts: list[str] = []
        for child in section.children:
            parts.extend(_serialize_section(child, pdf_path))
        return parts

    parts: list[str] = []

    # Header (livello 0 = sezione implicita pre-primo-header → no #)
    extra_body: str = ''
    if section.level > 0:
        title = _TITLE_TRAIL_RE.sub("", section.title).strip()
        if not title:
            pass  # titolo vuoto: nessun header, ma il contenuto viene comunque emesso
        else:
            title, extra_body = _split_long_title(title)
            hashes = "#" * section.level
            parts.append(f"{hashes} {title}")
            parts.append("")

    # Content: accumula righe di paragrafo consecutive in un unico blocco di testo
    pending: list[str] = []   # pezzi del paragrafo corrente
    if extra_body:
        pending.append(extra_body)

    def _flush() -> None:
        if not pending:
            return
        # Unisci i pezzi riparando la sillabazione inter-riga:
        # "de-" + "stino" → "destino"  (trattino finale + inizio minuscolo)
        joined = pending[0]
        for part in pending[1:]:
            if joined.endswith("-") and part and part[0].islower():
                joined = joined[:-1] + part
            else:
                joined = joined + " " + part
        parts.append(joined)
        parts.append("")
        pending.clear()

    for block in section.content:
        text = _serialize_block(block, pdf_path)
        if not text:
            continue

        if block.block_type == "list_item":
            _flush()
            parts.append(text)
        elif block.block_type == "table":
            _flush()
            parts.append(text)
            parts.append("")
        else:
            # Blocco paragrafo: unisci con il precedente oppure inizia nuovo paragrafo
            if pending and _is_para_break(block):
                _flush()
            pending.append(text)

    _flush()

    # Figli
    for child in section.children:
        parts.extend(_serialize_section(child, pdf_path))

    return parts


def serialize_tree(
    roots: list[Section],
    meta: dict,
    pdf_path: Path | None = None,
    include_frontmatter: bool = False,
) -> str:
    """
    Serializza la lista di Section radice in un documento Markdown.

    include_frontmatter: se True, inserisce blocco YAML con metadati.
    Nota: il frontmatter viene aggiunto dal runner, non qui, per mantenere
    raw.md privo di metadata soggetti a variazione.
    """
    parts: list[str] = []

    if include_frontmatter and meta:
        fm_lines = ["---", f"source: {meta.get('source', '')}"]
        if meta.get("title"):
            fm_lines.append(f'title: "{meta["title"]}"')
        if meta.get("author"):
            fm_lines.append(f'author: "{meta["author"]}"')
        if meta.get("year"):
            fm_lines.append(f"year: {meta['year']}")
        if meta.get("pages"):
            fm_lines.append(f"pages: {meta['pages']}")
        fm_lines += ["---", ""]
        parts.extend(fm_lines)

    for root in roots:
        root_parts = _serialize_section(root, pdf_path)
        parts.extend(root_parts)

    # Normalizza righe vuote consecutive (max 2)
    text = "\n".join(parts)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"
