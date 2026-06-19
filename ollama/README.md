# Ollama — Environment Check

Before proceeding with vectorisation you need to have installed:

- **Ollama** — local server for LLMs and embeddings
- an **embedding model** (e.g. `bge-m3`, `qwen3-embedding:0.6b`)
- an **LLM model** (e.g. `qwen3.5:4b`)
- **chromadb** — Python library for the vector store

---

## 1. Install Ollama

```bash
curl -fsSL https://ollama.com/install.sh | sh
```

Verify the service is running:

```bash
ollama list
```

### Uninstall Ollama

```bash
# Stop and remove the systemd service
sudo systemctl stop ollama
sudo systemctl disable ollama
sudo rm /etc/systemd/system/ollama.service
sudo systemctl daemon-reload

# Remove the binary
sudo rm /usr/local/bin/ollama

# Remove models and data (optional)
sudo rm -rf /usr/share/ollama

# Remove system user and group (optional)
sudo userdel ollama
sudo groupdel ollama
```

---

## 2. Download models

### Embedding model (recommended)

```bash
ollama pull bge-m3
```

Supported alternatives:

- `qwen3-embedding:0.6b` — same ecosystem as `qwen3.5:4b`, excellent multilingual
- `nomic-embed-text` — lighter, partially multilingual

If you change the embedding model from the one used in ingestion, re-run ingest with `--force` and update `EMBED_MODEL` in `config.py`.

### LLM model (recommended for 8 GB RAM)

```bash
ollama pull qwen3.5:4b
```

If you use a different model, update `OLLAMA_MODEL` in `config.py`.

### Uninstall a model

```bash
ollama rm qwen3.5:4b
ollama rm bge-m3
```

---

## 3. Install Python dependencies

```bash
source .venv/bin/activate
pip install -r requirements.txt
```

---

## 4. Check environment

```bash
source .venv/bin/activate
python ollama/check_env.py
```

Expected output (example):

```text
OK ollama found in PATH
OK ollama responding correctly
OK embedding available: bge-m3
OK LLM available: qwen3.5:4b
OK chromadb importable
OK Environment ready — proceed with vectorisation:
   python ingestion/ingest.py --stem <name>
```

---

## Next step

```bash
python ingestion/ingest.py --stem <name>
```
