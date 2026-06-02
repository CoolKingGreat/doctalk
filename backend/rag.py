"""RAG pipeline: model loading, retrieval, reranking, generation."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

from langchain_community.retrievers import BM25Retriever
from langchain_community.vectorstores import FAISS
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from llama_cpp import Llama

import config
from utils import DEVICE, N_GPU_LAYERS

logger = logging.getLogger(__name__)


PROMPT_TEMPLATE = """<|im_start|>system
You are a helpful AI study assistant. Use the following document excerpts to answer the user's question accurately and concisely.

Rules:
- Ground every claim in the excerpts; do not invent facts.
- If the excerpts do not contain enough information, say so plainly.
- When you draw a fact from an excerpt, you may reference it inline as [#N] using the excerpt number.
- Synthesize across excerpts when they complement each other.
- Use Markdown for structure (lists, bold, code blocks) when it helps clarity.

Excerpts:
{context}<|im_end|>
{history}<|im_start|>user
{question}<|im_end|>
<|im_start|>assistant
"""

STOP_TOKENS = ["<|im_end|>", "<|endoftext|>"]


@dataclass
class Citation:
    index: int            # 1-based label shown in prompt and UI
    source: str           # original filename
    page: int | None      # 1-based page number when available
    preview: str          # short excerpt for display

    def to_dict(self) -> dict:
        return {"index": self.index, "source": self.source, "page": self.page, "preview": self.preview}


@dataclass
class ChatMessage:
    role: str  # "user" or "assistant"
    content: str


class RagPipeline:
    """Holds the LLM, embeddings, vector store, optional reranker, and document manifest."""

    def __init__(self) -> None:
        self.llm: Llama | None = None
        self.embeddings: HuggingFaceEmbeddings | None = None
        self.vector_store: FAISS | None = None
        self.bm25: BM25Retriever | None = None
        self.reranker = None  # sentence_transformers.CrossEncoder
        self.documents: list[str] = []  # ordered list of source filenames

    # ---------- lifecycle ----------

    def load(self) -> None:
        logger.info("Loading LLM from %s", config.MODEL_PATH)
        self.llm = Llama(
            model_path=config.MODEL_PATH,
            n_ctx=config.N_CTX,
            n_gpu_layers=N_GPU_LAYERS,
            verbose=False,
        )

        logger.info("Loading embedding model %s on %s", config.EMBEDDING_MODEL, DEVICE)
        self.embeddings = HuggingFaceEmbeddings(
            model_name=config.EMBEDDING_MODEL,
            model_kwargs={"device": DEVICE},
            encode_kwargs={"normalize_embeddings": True},
        )

        if config.USE_RERANKER:
            try:
                from sentence_transformers import CrossEncoder

                logger.info("Loading reranker %s", config.RERANKER_MODEL)
                self.reranker = CrossEncoder(config.RERANKER_MODEL, device=DEVICE)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Reranker unavailable, falling back to dense-only retrieval: %s", exc)
                self.reranker = None

        self._load_index()

    def shutdown(self) -> None:
        self.llm = None
        self.embeddings = None
        self.vector_store = None
        self.bm25 = None
        self.reranker = None
        self.documents = []

    # ---------- index persistence ----------

    def _load_index(self) -> None:
        config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        manifest = self._read_manifest()
        self.documents = manifest.get("documents", [])

        index_file = config.INDEX_DIR / "index.faiss"
        if index_file.exists() and self.embeddings is not None:
            try:
                self.vector_store = FAISS.load_local(
                    str(config.INDEX_DIR),
                    self.embeddings,
                    allow_dangerous_deserialization=True,
                )
                if not self.documents:
                    # Manifest missing (legacy index) — rebuild source list from chunks.
                    seen: list[str] = []
                    for doc in self.vector_store.docstore._dict.values():  # type: ignore[attr-defined]
                        src = doc.metadata.get("source")
                        if src and src not in seen:
                            seen.append(src)
                    self.documents = seen
                    if seen:
                        self._write_manifest({"documents": self.documents})
                self._rebuild_bm25()
                logger.info("Loaded FAISS index with %d documents", len(self.documents))
            except Exception as exc:  # noqa: BLE001
                logger.exception("Failed to load FAISS index: %s", exc)
                self.vector_store = None
        else:
            logger.info("No existing FAISS index found; starting empty")

    def _save_index(self) -> None:
        if self.vector_store is None:
            return
        config.INDEX_DIR.mkdir(parents=True, exist_ok=True)
        self.vector_store.save_local(str(config.INDEX_DIR))
        self._write_manifest({"documents": self.documents})

    def _read_manifest(self) -> dict:
        if not config.MANIFEST_PATH.exists():
            return {}
        try:
            return json.loads(config.MANIFEST_PATH.read_text())
        except Exception:  # noqa: BLE001
            return {}

    def _write_manifest(self, data: dict) -> None:
        config.MANIFEST_PATH.write_text(json.dumps(data, indent=2))

    # ---------- ingestion ----------

    def add_documents(self, chunks: list[Document], source: str) -> int:
        if not chunks:
            return 0
        if self.embeddings is None:
            raise RuntimeError("Embeddings not loaded")

        for chunk in chunks:
            chunk.metadata = {**chunk.metadata, "source": source}

        if self.vector_store is None:
            self.vector_store = FAISS.from_documents(chunks, self.embeddings)
        else:
            self.vector_store.add_documents(chunks)

        if source not in self.documents:
            self.documents.append(source)

        self._rebuild_bm25()
        self._save_index()
        return len(chunks)

    def remove_document(self, source: str) -> bool:
        if self.vector_store is None or source not in self.documents:
            return False

        kept_docs: list[Document] = []
        for doc_id, doc in list(self.vector_store.docstore._dict.items()):  # type: ignore[attr-defined]
            if doc.metadata.get("source") != source:
                kept_docs.append(doc)

        self.documents = [d for d in self.documents if d != source]

        if kept_docs:
            self.vector_store = FAISS.from_documents(kept_docs, self.embeddings)
        else:
            self.vector_store = None

        self._rebuild_bm25()
        self._save_index()
        return True

    # ---------- retrieval ----------

    def _rebuild_bm25(self) -> None:
        if self.vector_store is None:
            self.bm25 = None
            return
        docs = list(self.vector_store.docstore._dict.values())  # type: ignore[attr-defined]
        if not docs:
            self.bm25 = None
            return
        retriever = BM25Retriever.from_documents(docs)
        retriever.k = config.RETRIEVAL_K
        self.bm25 = retriever

    def retrieve(self, query: str, doc_filter: str | None = None) -> list[Document]:
        if self.vector_store is None:
            return []

        dense_hits = self.vector_store.similarity_search(query, k=config.RETRIEVAL_K)
        sparse_hits = self.bm25.invoke(query) if self.bm25 is not None else []

        merged: dict[str, Document] = {}
        for doc in [*dense_hits, *sparse_hits]:
            if doc_filter and doc.metadata.get("source") != doc_filter:
                continue
            key = (doc.metadata.get("source"), doc.metadata.get("page"), doc.page_content[:80])
            merged[str(key)] = doc

        candidates = list(merged.values())
        if not candidates:
            return []

        if self.reranker is not None and len(candidates) > config.FINAL_K:
            pairs = [(query, doc.page_content) for doc in candidates]
            scores = self.reranker.predict(pairs)
            ranked = sorted(zip(scores, candidates), key=lambda x: float(x[0]), reverse=True)
            return [doc for _, doc in ranked[: config.FINAL_K]]

        return candidates[: config.FINAL_K]

    # ---------- generation ----------

    def build_prompt(
        self,
        question: str,
        context_chunks: list[Document],
        history: list[ChatMessage] | None = None,
    ) -> tuple[str, list[Citation]]:
        citations: list[Citation] = []
        rendered: list[str] = []
        for i, doc in enumerate(context_chunks, start=1):
            source = doc.metadata.get("source", "unknown")
            page = doc.metadata.get("page")
            page_label = f", page {page + 1}" if isinstance(page, int) else ""
            rendered.append(f"[#{i}] (from {source}{page_label})\n{doc.page_content}")
            citations.append(
                Citation(
                    index=i,
                    source=source,
                    page=(page + 1) if isinstance(page, int) else None,
                    preview=_clip(doc.page_content, 240),
                )
            )

        context_str = "\n\n".join(rendered) if rendered else "(no excerpts retrieved)"

        history_str = ""
        if history:
            parts: list[str] = []
            for msg in history[-6:]:
                role = "user" if msg.role == "user" else "assistant"
                parts.append(f"<|im_start|>{role}\n{msg.content}<|im_end|>\n")
            history_str = "".join(parts)

        prompt = PROMPT_TEMPLATE.format(context=context_str, history=history_str, question=question)
        return prompt, citations

    def stream_completion(self, prompt: str) -> Iterator[str]:
        if self.llm is None:
            raise RuntimeError("LLM not loaded")
        stream = self.llm(
            prompt,
            max_tokens=config.MAX_TOKENS,
            stop=STOP_TOKENS,
            echo=False,
            stream=True,
        )
        for chunk in stream:
            yield chunk["choices"][0]["text"]


def _clip(text: str, limit: int) -> str:
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    return text[: limit - 1].rstrip() + "…"


# Convenience for tests / scripts
def chunks_from_pdf(pdf_path: str | Path) -> list[Document]:
    from langchain_community.document_loaders import PyMuPDFLoader
    from langchain_text_splitters import RecursiveCharacterTextSplitter

    loader = PyMuPDFLoader(str(pdf_path))
    documents = loader.load()
    if not documents:
        return []
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=config.CHUNK_SIZE,
        chunk_overlap=config.CHUNK_OVERLAP,
    )
    return splitter.split_documents(documents)


__all__ = ["RagPipeline", "Citation", "ChatMessage", "chunks_from_pdf"]


def iter_documents(docs: Iterable[Document]) -> list[Document]:
    return list(docs)
