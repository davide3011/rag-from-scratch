# RAG from scratch

I am passionate about artificial intelligence and this project was born from the curiosity to understand how a RAG system really works by building it from scratch, without using frameworks that hide the details. No external APIs, no data leaving the machine: everything runs locally.

The result is a complete pipeline that transforms PDFs into a queryable assistant in natural language. I developed and tested it primarily on engineering technical manuals — dense documents with formulas, tables and deep section hierarchies — but it works on any well-structured PDF: academic papers, technical documentation, personal archives.

The idea is simple: MinerU extracts text from the PDF producing structured Markdown, the chunker splits it into coherent semantic blocks, embeddings transform them into numerical vectors, ChromaDB indexes them, and Ollama generates answers starting from the most relevant chunks for the question. Every component is replaceable and configurable.

**Stack:** Python · MinerU · ChromaDB · Ollama  
**Chunking:** AST-based, deterministic, no LLM  
**Embedding + Generation:** Ollama (local, no data sent to external servers)  
**License:** [MIT](LICENSE)

The PDF is converted by **MinerU** into a structured Markdown file (`sources/<stem>.md`). The **chunker** analyses it and produces a list of semantic chunks (`chunks/<stem>/chunks.json`). The **ingest** module generates embeddings via Ollama and indexes them in ChromaDB (`chroma_db/`). Finally **rag.py** (or the GUI) receives the question, retrieves the most relevant chunks and generates the answer.

---

## Minimum requirements

| Resource | Minimum | Notes |
|----------|---------|-------|
| Python | 3.10 – 3.13 | tested on 3.11 |
| RAM | 8 GB | 16 GB+ for large LLM models |
| Disk | 5 GB free | + Ollama model space (~4 GB for bge-m3 + qwen3.5:4b) |
| GPU | not required | significantly speeds up MinerU and LLM models |
| OS | Linux, macOS, Windows (WSL2) | |

**Python dependencies** — installed via `requirements.txt`:

- `chromadb` — local vector database
- `markdown-it-py` + `mdit-py-plugins` — AST-based Markdown parser for chunking
- `PySide6` — desktop GUI (optional, only for the GUI)

**External dependencies:**

- [Ollama](https://ollama.com) — local server for embedding and LLM generation
- [MinerU](https://github.com/opendatalab/MinerU) — PDF → Markdown conversion (optional if you already have `.md` files)

---

## Environment setup

```bash
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
```

---

## Step 1 — Convert PDFs with MinerU

MinerU extracts text from PDFs producing structured Markdown with tables, formulas and images. It also handles scanned PDFs via OCR.

### Option A — Google Colab (recommended, uses Google's free GPU)

The `mineru.ipynb` notebook runs MinerU on Colab using the free GPU. It is the most convenient choice if you don't have a local GPU or if the PDFs are large.

1. Open `mineru.ipynb` on Google Colab
2. Upload your PDFs to the `input/` folder indicated in the cells
3. Run all cells — at the end a ZIP is downloaded for each document
4. Extract the ZIPs into the `sources/` folder of the project:

```
sources/
└── <stem>_output/
    └── auto/
        ├── <stem>.md       ← pipeline input
        └── images/
```

### Option B — Local installation

```bash
pip install "mineru[all]"    # downloads ~15 GB of models on first run

mineru -p document.pdf -o sources/<stem>_output/ -b pipeline
# With CUDA GPU:
mineru -p document.pdf -o sources/<stem>_output/ -b hybrid-auto-engine
```

---

## Step 2 — Chunking

The chunker analyses the Markdown with an AST parser, identifies semantic blocks (paragraphs, tables, formulas, code) and packs them into chunks optimised for retrieval.

```bash
python chunks/chunker.py --stem <stem>     # single document
python chunks/chunker.py                   # all documents in sources/
python chunks/chunker.py --stem <stem> --force   # regenerate even if already present
```

Output in `chunks/<stem>/`: `chunks.json`, `meta.json`, `report.json`.

### Configuration — `chunks/config.py`

| Parameter | Default | Description |
|-----------|---------|-------------|
| `max_chars` | `1200` | Maximum chunk size (characters) |
| `min_chars` | `80` | Minimum threshold; smaller chunks are merged into the next one |
| `target_chars` | `800` | Target size for block packing |
| `context_depth` | `3` | Heading levels included as prefix in the embedding text |
| `skip_headings` | see file | Sections skipped entirely (index, summary, etc.) |
| `skip_pre_heading` | `True` | Skip content before the first heading (covers, etc.) |
| `atomic_types` | `table, code, list, math, html` | Block types that are never split |

**How to choose chunking parameters:**

- **`max_chars` and `target_chars`**: depend on the average paragraph length of your document and the context window of the embedding model. With `bge-m3` (8192 tokens) the default values work well for most technical manuals. If your paragraphs are very short (reference-style documentation), lower `target_chars` to 400–500 to avoid overly heterogeneous chunks. If they are very long (narrative texts), you can go up to 1500–2000.
- **`context_depth`**: determines how many heading levels are prepended to the text in the embedding (e.g. "Chapter 3 > Section 3.2 > content"). Value 2–3 is optimal for documents with deep hierarchy such as technical manuals. For flat documents (single heading level) set it to 1.
- **`skip_headings`**: add the titles of sections you do not want to index (indexes, bibliographies, acknowledgements). The comparison is case-insensitive and by prefix, so `"appendix"` also catches "Appendix A", "Appendix B", etc.
- **`min_chars`**: leave at default unless the document has many single-line paragraphs (captions, labels) that you want to exclude — in that case raise it to 150–200.

---

## Step 3 — Vectorisation (ingest)

Generates embeddings for the chunks and indexes them in ChromaDB. Requires Ollama to be running.

```bash
ollama serve                               # start Ollama if not already running
ollama pull bge-m3                         # embedding model (once only)

python ingestion/ingest.py --stem <stem>   # single document
python ingestion/ingest.py --collection <name> --stems doc1 doc2 doc3   # multi-document
python ingestion/ingest.py --stem <stem> --force   # regenerate after changes
```

With `--collection` all documents are indexed together and can be queried with a single query — useful when topics overlap or you want to compare documents.

### Configuration — `ingestion/config.py`

| Parameter | Default | Description |
|-----------|---------|-------------|
| `EMBED_MODEL` | `bge-m3` | Ollama model for embeddings |
| `EMBED_MAX_CHARS` | `6000` | Maximum characters sent to the model per chunk |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama server URL |

**How to choose the embedding model:**

The full catalogue is available at [ollama.com/search?c=embedding](https://ollama.com/search?c=embedding). Some reference points:

| Model | Size | Notes |
|-------|------|-------|
| `bge-m3` | ~1 GB | Recommended: multilingual, robust on technical texts, 8192 token window |
| `nomic-embed-text` | ~274 MB | Lightweight, good for quick tests; English only |
| `mxbai-embed-large` | ~670 MB | High quality on English benchmarks |
| `bge-large` | ~670 MB | Large bge variant, multilingual |
| `snowflake-arctic-embed` | ~670 MB | Optimised for retrieval on long texts |
| `all-minilm` | ~46 MB | Very lightweight, reduced quality |

**Note:** if you change `EMBED_MODEL` you must re-run ingest with `--force` on all documents — vectors generated by different models are not compatible.

---

## Step 4 — Querying

### From terminal

```bash
ollama pull qwen3.5:4b                     # LLM model (once only)

python rag/rag.py --collection <name>      # interactive RAG
python rag/rag.py --stem <stem>            # shortcut for single-document collection

python rag/retrieve.py --collection <name> # pure retrieval without LLM (debug)
python rag/retrieve.py --stem <stem> --top-k 10
```

In the loop: type your question and press Enter. Add `-v` at the end to see the retrieved chunks with their similarity scores.

### With the desktop GUI

```bash
python gui/main.py
python gui/main.py --collection <name>
```

The GUI displays answers with rendered Markdown and mathematical formulas (KaTeX). The light/dark theme can be selected from the button in the top right.

### Configuration — `rag/config.py`

| Parameter | Default | Description |
|-----------|---------|-------------|
| `OLLAMA_MODEL` | `qwen3.5:4b` | LLM model for generation |
| `TOP_K` | `6` | Number of chunks retrieved per question |
| `TEMPERATURE` | `0.2` | 0 = deterministic, higher values = more creative |
| `NO_THINK` | `True` | Disables internal reasoning (faster; Qwen3 models only) |
| `OLLAMA_URL` | `http://localhost:11434` | Ollama server URL |
| `SYSTEM_PROMPT` | see file | System instructions sent to the model before the context |

**How to choose RAG parameters:**

- **`OLLAMA_MODEL`**: the full catalogue is at [ollama.com/library](https://ollama.com/library). Choose based on available RAM:

  | Model | Indicative RAM | Notes |
  |-------|---------------|-------|
  | `qwen3:1.7b` | ~1.5 GB | Minimum; good only for simple questions |
  | `phi4-mini` | ~2.5 GB | Compact but surprisingly capable |
  | `qwen3.5:4b` | ~2.5 GB | Recommended default: good quality/speed balance |
  | `gemma3:4b` | ~3 GB | Google alternative, good on Italian |
  | `llama3.2:3b` | ~2 GB | Fast, good for English |
  | `mistral:7b` | ~4.5 GB | Solid on technical texts in Italian and English |
  | `qwen3:8b` | ~5 GB | High quality, requires 16+ GB total RAM |
  | `llama3.1:8b` | ~5 GB | Meta, excellent reasoning, mainly English |
  | `deepseek-r1:8b` | ~5 GB | Advanced reasoning; slower but precise on complex questions |

- **`TOP_K`**: how many chunks are retrieved and included in the context. Low values (3–4) give more precise answers but risk missing information spread across multiple sections. High values (8–10) give more context but increase generation time and can introduce noise. 6 is a good default for technical manuals.
- **`TEMPERATURE`**: for factual questions on technical documents keep it low (0.1–0.2). Higher values (0.5–0.7) are useful only if you want more discursive or comparative answers.
- **`NO_THINK`**: `True` makes answers faster by disabling internal reasoning in Qwen3 models. Set to `False` for complex questions requiring multi-step reasoning.
- **`SYSTEM_PROMPT`**: customise it based on the type of document. The default is calibrated for technical documents in Italian. If you use English documents or want more structured answers, edit it directly in the file.
