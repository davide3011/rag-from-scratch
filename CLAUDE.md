# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

---

## Language and behavior

- **Language:** Always reply in English.
- **Before executing any instruction**, state:
  1. How you intend to proceed (approach, files involved).
  2. If the instruction has conceptual problems — and why — with an alternative proposal.
  3. Wait for confirmation or correction before touching code, unless the instruction is trivial (rename, formatting).

---

## Mission

RAG pipeline on PDF documents, entirely local. PDF → Markdown conversion is delegated to **MinerU** (external tool). This repository handles: chunking, vectorisation, retrieval/generation and desktop GUI.

The PDF is converted by MinerU into structured Markdown. The chunker analyses it and produces semantic chunks. The ingest module generates embeddings via Ollama and indexes them in ChromaDB. Finally `rag/rag.py` (or the GUI) receives the question, retrieves the most relevant chunks and generates the answer.

---

## Invariant rules

- **Venv:** Use `.venv/bin/python`. Never system `pip`/`python`.
- **No LLM in the pipeline:** chunking and cleaning must be rule-based and reproducible.
- **Immutable input:** Never modify files in `sources/`. The chunker only writes to `chunks/<stem>/`.

---

## Input — MinerU structure

```
sources/<stem>_output/auto/<stem>.md        ← structured Markdown (pipeline input)
sources/<stem>_output/auto/images/          ← extracted images
```

`<stem>` = document name, used as identifier in all commands.

---

## Commands

```bash
# Setup
python -m venv .venv && source .venv/bin/activate && pip install -r requirements.txt

# Chunking
.venv/bin/python chunks/chunker.py --stem <stem>
.venv/bin/python chunks/chunker.py                          # all stems in sources/
.venv/bin/python chunks/chunker.py --stem <stem> --force    # regenerate even if already present

# Vectorisation (requires Ollama running)
.venv/bin/python ingestion/ingest.py --stem <stem>
.venv/bin/python ingestion/ingest.py --collection <name> --stems doc1 doc2 doc3
.venv/bin/python ingestion/ingest.py --stem <stem> --force

# Interactive RAG
.venv/bin/python rag/rag.py --collection <name>
.venv/bin/python rag/rag.py --stem <stem>

# Pure retrieval (debug without LLM)
.venv/bin/python rag/retrieve.py --stem <stem>
.venv/bin/python rag/retrieve.py --collection <name> --top-k 10

# Desktop GUI
.venv/bin/python gui/main.py
.venv/bin/python gui/main.py --collection <name>

# Ollama environment check
.venv/bin/python ollama/check_env.py
```

---

## Architecture

### Chunking — `chunks/`

| File | Responsibility |
|------|---------------|
| `chunker.py` | Entry point: reads `<stem>.md`, orchestrates parser → segmenter → packer → validator |
| `parser.py` | Markdown → `Block` AST via markdown-it-py |
| `segmenter.py` | AST → sequence of `Block` with header_path and heading context |
| `packer.py` | `Block[]` → `Chunk[]` with min/target/max packing |
| `validator.py` | Verifies integrity and consistency of produced chunks |
| `models.py` | Dataclasses: `Block`, `Chunk`, `Diagnostics`, `ChunkingResult` |
| `config.py` | `ChunkerConfig`: `max_chars`, `min_chars`, `target_chars`, `context_depth`, `skip_headings`, `atomic_types` |

Output per stem: `chunks/<stem>/chunks.json`, `chunks/<stem>/meta.json`, `chunks/<stem>/report.json`

**Chunk schema** (`chunks.json`):

| Field | Description |
|-------|-------------|
| `chunk_id` | Unique identifier |
| `content_for_embedding` | Text with heading prefix, used to generate the vector |
| `content_original` | Original text without prefix, stored in ChromaDB |
| `header_path` | List of `{level, text}` dicts — chunk heading hierarchy |
| `content_type` | Dominant block type (`paragraph`, `table`, `code`, etc.) |
| `flags` | Dict: `has_code`, `has_table`, `has_math`, `is_overflow` |
| `chunk_index` | Ordinal position in the document |
| `start_line` / `end_line` | Source lines in the Markdown |
| `chars` | Length in characters of `content_original` |

### Vectorisation — `ingestion/`

| File | Responsibility |
|------|---------------|
| `ingest.py` | Reads `chunks.json`, generates embeddings via Ollama, indexes in ChromaDB |
| `config.py` | `EMBED_MODEL` (default: `bge-m3`), `EMBED_MAX_CHARS`, `OLLAMA_URL` |

Persistent ChromaDB in `chroma_db/`. Supports multi-document collections (`--collection`).

### RAG — `rag/`

| File | Responsibility |
|------|---------------|
| `rag.py` | Interactive loop: retrieval + Ollama generation |
| `retrieve.py` | Pure retrieval (debug without LLM) |
| `config.py` | `TOP_K`, `TEMPERATURE`, `NO_THINK`, `OLLAMA_MODEL`, `OLLAMA_URL`, `SYSTEM_PROMPT` |

### GUI — `gui/`

| File | Responsibility |
|------|---------------|
| `main.py` | PySide6 entry point, argparse `--collection` |
| `chat_window.py` | `QMainWindow`: top bar (collection combo + theme toggle), `QWebEngineView`, input bar |
| `worker.py` | `QThread`: runs retrieve + build_prompt + call_ollama in background |
| `chat.html` | HTML template with marked.js + KaTeX (CDN); JS functions: `addMessage`, `addThinking`, `removeThinking`, `setTheme` |

Light/dark themes managed via CSS custom properties in `chat.html` and Qt stylesheet in `chat_window.py`.

### Utilities — `ollama/`

| File | Responsibility |
|------|---------------|
| `check_env.py` | Verifies that Ollama is running and configured models are available |
| `test_ollama.py` | End-to-end embedding and generation test |
