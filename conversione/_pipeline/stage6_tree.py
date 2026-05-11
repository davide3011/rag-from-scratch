"""Stage 6: ricostruzione albero documentale — Section con parent-child stack-based."""
from .models import Block, Section


def build_tree(blocks: list[Block]) -> list[Section]:
    """
    Costruisce l'albero di Section dalla lista ordinata di Block.

    Algoritmo stack-based:
    - header_candidate → nuova Section; pop stack finché livello >= nuovo livello.
    - Altri block → aggiunti al content della Section in cima allo stack.
    - Testo prima del primo header → sezione implicita (title="", level=0).
    """
    roots: list[Section] = []
    stack: list[Section] = []   # sezioni aperte, ordinate per livello crescente

    def _current() -> Section | None:
        return stack[-1] if stack else None

    def _push(section: Section) -> None:
        """Inserisce la nuova sezione nell'albero rispettando la gerarchia."""
        # Pop sezioni con livello >= al nuovo (nuovo header chiude i predecessori allo stesso livello)
        while stack and stack[-1].level >= section.level:
            stack.pop()

        if stack:
            stack[-1].children.append(section)
        else:
            roots.append(section)

        stack.append(section)

    for block in blocks:
        if block.block_type == "header_candidate" and block.level > 0:
            new_section = Section(
                title=block.text.strip(),
                level=block.level,
                page_start=block.page,
                source_block=block,
            )
            _push(new_section)
        elif block.block_type == "ignore":
            continue
        else:
            cur = _current()
            if cur is None:
                # Testo prima del primo header → sezione implicita
                implicit = Section(title="", level=0, page_start=block.page)
                roots.append(implicit)
                stack.append(implicit)
                cur = implicit
            cur.content.append(block)

    return roots
