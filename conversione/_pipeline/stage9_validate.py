"""Stage 9: validazione strutturale del Markdown finale."""
import re
from dataclasses import dataclass, field


_HEADER_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_TABLE_ROW_RE = re.compile(r"^\|.+\|$")


@dataclass
class ValidationResult:
    is_valid: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "valid": self.is_valid,
            "errors": self.errors,
            "warnings": self.warnings,
        }


def validate_markdown(text: str, page_count: int = 0) -> ValidationResult:
    """
    Valida l'integrità strutturale del Markdown.

    Check 1: no salti di livello heading
    Check 2: no sezioni vuote eccessive
    Check 3: tabelle con colonne inconsistenti
    Check 4: ordine heading ragionevole
    """
    lines = text.split("\n")
    errors: list[str] = []
    warnings: list[str] = []

    # ── Check 1: salti di livello ─────────────────────────────────────────────
    last_level = 0
    level_jumps = 0
    for i, line in enumerate(lines, 1):
        m = _HEADER_RE.match(line)
        if m:
            level = len(m.group(1))
            if last_level > 0 and level > last_level + 1:
                level_jumps += 1
            last_level = level
    if level_jumps > 0:
        errors.append(f"Salti di livello heading non riparati: {level_jumps}")

    # ── Check 2: sezioni vuote ────────────────────────────────────────────────
    header_indices = [i for i, l in enumerate(lines) if _HEADER_RE.match(l)]
    total_sections = len(header_indices)
    empty_sections = 0
    for idx in range(len(header_indices)):
        start = header_indices[idx] + 1
        end = header_indices[idx + 1] if idx + 1 < len(header_indices) else len(lines)
        content_lines = [l for l in lines[start:end] if l.strip() and not _HEADER_RE.match(l)]
        if not content_lines:
            empty_sections += 1

    if total_sections > 0:
        empty_ratio = empty_sections / total_sections
        if empty_ratio > 0.30:
            errors.append(
                f"Troppe sezioni vuote: {empty_sections}/{total_sections} "
                f"({empty_ratio:.0%})"
            )
        elif empty_ratio > 0.10:
            warnings.append(
                f"Sezioni vuote: {empty_sections}/{total_sections} ({empty_ratio:.0%})"
            )

    # ── Check 3: colonne tabelle inconsistenti ────────────────────────────────
    in_table = False
    table_cols: int | None = None
    inconsistent_tables = 0
    for line in lines:
        if _TABLE_ROW_RE.match(line.strip()):
            cols = line.count("|") - 1
            if not in_table:
                in_table = True
                table_cols = cols
            elif table_cols is not None and cols != table_cols:
                inconsistent_tables += 1
                table_cols = None  # non segnalare ulteriori righe della stessa tabella
        else:
            in_table = False
            table_cols = None
    if inconsistent_tables > 0:
        warnings.append(f"Tabelle con colonne inconsistenti: {inconsistent_tables}")

    # ── Check 4: struttura minima ─────────────────────────────────────────────
    if total_sections == 0:
        warnings.append("Nessun header rilevato — documento non strutturato")

    is_valid = len(errors) == 0
    return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)
