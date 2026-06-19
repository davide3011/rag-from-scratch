# ─── Configurazione embedding ─────────────────────────────────────────────────

# Modello di embedding usato da Ollama.
# Deve corrispondere al modello usato durante la vettorizzazione.
# Se cambi questo, riesegui ingest.py con --force su tutti gli stem.
EMBED_MODEL = "bge-m3"

# Caratteri massimi inviati al modello di embedding.
# Il testo viene troncato SOLO per il vettore; il documento completo
# rimane in ChromaDB.
EMBED_MAX_CHARS: int = 6000

# URL del server Ollama (default: locale sulla porta 11434).
OLLAMA_URL = "http://localhost:11434"
