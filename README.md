# doctalk

A local, private RAG chatbot for PDFs. Upload one or more documents, ask
questions, and get streamed answers with page-level citations — without any
data ever leaving your machine.

- **Backend** — FastAPI + `llama-cpp-python` running a local GGUF model
  (Qwen3-4B Instruct by default), `bge-m3` embeddings, FAISS for dense
  retrieval, BM25 for sparse, and an optional cross-encoder reranker.
  Responses stream over SSE.
- **Frontend** — React + Vite + TypeScript. Drag-and-drop uploads, markdown
  rendering, expandable per-message citations, abortable generation, and a
  conversation that survives reloads via `localStorage`.

## Features

- 🔒 **Fully local** — no API keys, no network calls during chat
- ⚡ **Streaming** — tokens render as they're generated; Stop button aborts
- 📑 **Citations** — every answer includes which document and page it came from
- 🧠 **Hybrid retrieval** — dense (FAISS / bge-m3) + sparse (BM25), with an
  optional cross-encoder reranker for top-k selection
- 📚 **Multi-document** — index many PDFs at once; filter chat to a single one
- 💬 **Conversational memory** — recent turns are passed to the model
- ♻️ **Persistent index** — FAISS + manifest survive restarts
- ⌨️ **Keyboard-friendly** — Enter sends, Shift+Enter newlines

## Repository layout

```
backend/        # FastAPI app + RAG pipeline
  config.py     # env-driven settings
  rag.py        # LLM + embeddings + retrieval + generation
  ingestion.py  # PDF chunking → vector store
  main.py       # /api routes, SSE streaming
frontend/       # React + Vite UI
  src/components/
  src/hooks/
docker-compose.yaml
```

## Quick start (local dev)

### 1. Download a model

```bash
mkdir -p backend/models
# Place a GGUF file (e.g. Qwen3-4B-Instruct-2507-Q8_0.gguf) into backend/models/
# or override the path via the MODEL_PATH env var.
```

### 2. Backend

```bash
python -m venv venv
source venv/bin/activate
pip install -r backend/requirements.txt
cd backend
uvicorn main:app --reload
```

On Apple Silicon, `llama-cpp-python` and `torch` will use Metal automatically.
First run downloads the `bge-m3` embedding model (~2.2 GB) and, if reranking is
enabled, a small cross-encoder.

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

The dev server proxies `/api/*` to `http://localhost:8000` (set
`VITE_BACKEND_URL` to override). Open <http://localhost:5173>.

## Docker

```bash
docker compose up --build
```

`backend/models/` and `backend/db/` are mounted as volumes so the model and
index persist across container rebuilds. The frontend container serves the
built bundle through nginx, which also proxies `/api/` to the backend.

## Configuration

All settings are environment variables (see `backend/config.py`):

| Variable          | Default                                            | Meaning                                   |
| ----------------- | -------------------------------------------------- | ----------------------------------------- |
| `MODEL_PATH`      | `backend/models/Qwen3-4B-Instruct-2507-Q8_0.gguf`  | GGUF model file                           |
| `EMBEDDING_MODEL` | `BAAI/bge-m3`                                      | Sentence-transformers embedding model     |
| `RERANKER_MODEL`  | `cross-encoder/ms-marco-MiniLM-L-6-v2`             | Optional cross-encoder reranker           |
| `USE_RERANKER`    | `true`                                             | Disable to skip the reranker download     |
| `CHUNK_SIZE`      | `1000`                                             | Characters per chunk                      |
| `CHUNK_OVERLAP`   | `200`                                              | Overlap between chunks                    |
| `RETRIEVAL_K`     | `20`                                               | Candidates from each retriever            |
| `FINAL_K`         | `4`                                                | Excerpts passed to the LLM                |
| `MAX_TOKENS`      | `768`                                              | Generation budget                         |
| `N_CTX`           | `4096`                                             | LLM context window                        |
| `MAX_UPLOAD_MB`   | `50`                                               | Upload size cap                           |
| `ALLOWED_ORIGINS` | `localhost:5173,127.0.0.1:5173,localhost`          | Comma-separated CORS allowlist            |

## API

All routes live under `/api`:

| Method | Path                  | Description                              |
| ------ | --------------------- | ---------------------------------------- |
| GET    | `/api/status`         | List indexed documents, reranker state   |
| POST   | `/api/upload`         | Multipart PDF upload                     |
| POST   | `/api/chat`           | Streaming chat (SSE)                     |
| DELETE | `/api/documents/{n}`  | Remove a document and rebuild the index  |

The chat endpoint streams these SSE events:

- `event: citations` — the retrieved excerpts (source, page, preview)
- `event: token` — incremental generation chunks
- `event: done` — generation finished
- `event: error` — fatal error mid-stream

## Notes

- The FAISS index lives in `backend/db/` (with a sidecar `manifest.json`
  listing the indexed source filenames). Delete the directory to start over.
- Uploaded PDFs are streamed to a `tempfile`, ingested, and deleted — they
  are never persisted to disk under the user-supplied filename.
- `llama-cpp-python` calls are wrapped in `run_in_threadpool` so the FastAPI
  event loop stays responsive during generation.

## License

MIT — see `LICENSE` if present, otherwise treat as MIT for personal use.
