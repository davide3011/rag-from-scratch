# Ingestion — Vectorisation

Reads the chunks produced by the chunker, generates embeddings via Ollama and
saves them in ChromaDB (persistent vector store on disk).

---

## Prerequisites

- Chunking completed (`chunks/<stem>/chunks.json` exists)
- Ollama running with the embedding model downloaded
- `chromadb` installed (`pip install -r requirements.txt`)

---

## Environment check

Before running ingestion, verify that Ollama and the models are available:

```bash
.venv/bin/python ollama/check_env.py
```

---

## Model configuration

The embedding model is read from **`config.py`**:

```python
# config.py
EMBED_MODEL = "qwen3-embedding:0.6b"   # ← change here
```

> The model chosen here must match the one used in rag.py.
> If you change it after already vectorising, you must re-run ingestion with `--force`.

---

## Usage

```bash
# Vectorise a single document
.venv/bin/python ingestion/ingest.py --stem <name>

# Vectorise all documents found in chunks/
.venv/bin/python ingestion/ingest.py

# Overwrite an existing collection
.venv/bin/python ingestion/ingest.py --stem <name> --force

# Override model (without modifying config.py)
.venv/bin/python ingestion/ingest.py --stem <name> --model bge-m3
```

---

## Output

Vectors are saved in `chroma_db/<stem>/` as a ChromaDB collection with
cosine distance. The directory is ignored by git (generated automatically).

---

## Supported models

Same models recommended in the [ollama README](../ollama/README.md).
The model must be downloaded in Ollama before running this script
(`ollama pull <model>`).

---

## Golden rules for optimal parameters

### Embedding model

**Use a multilingual model for non-English texts.**
English-first models (`mxbai-embed-large`, `all-minilm`)
produce lower-quality vectors on Italian and other languages, with less precise retrieval.
First choice: `bge-m3` — excellent multilingual, 1024 dimensions, 8192 token window.

**More dimensions = more precise retrieval, but more disk space.**

| Dimensions | Models | When to use |
|---|---|---|
| 1024 | `bge-m3`, `qwen3-embedding:0.6b` | technical documents, long texts |
| 768 | `nomic-embed-text` | lightweight, partially multilingual |
| 384 | `all-minilm` | quick tests only |

**Use the same LLM + embedding family when possible.**
`qwen3-embedding` + `qwen3.5` share tokenizer and semantic space —
retrieval is more consistent compared to models from different families.

### Consistency between ingest and retrieval

**`EMBED_MODEL` must be identical in `ingest.py` and `rag.py`.**
ChromaDB stores vectors generated with a specific model. If `rag.py` uses a
different model for the search query, the vector spaces do not match
and retrieval returns random results — with no visible error.

**After changing `EMBED_MODEL`, always re-run with `--force`.**
Without `--force` the script skips the existing collection — the old vectors
(generated with the previous model) remain and continue to be used by `rag.py`.

```bash
# Model change → always recreate the collection
.venv/bin/python ingestion/ingest.py --stem <name> --force
```

### When to use `--force`

| Situation | `--force` required? |
|---|---|
| First run | No |
| You changed `EMBED_MODEL` | **Yes** |
| You improved chunks in chunks/ | **Yes** |
| You added new documents (different stem) | No |
| You just want to verify it works | No |

### Vector distance

The script uses **cosine distance** (hardcoded), which is the correct choice for
text embeddings — it measures the angle between vectors regardless of their
length. Do not change this parameter.
