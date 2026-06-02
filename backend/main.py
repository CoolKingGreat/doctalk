"""FastAPI app for the AI Study Assistant.

All routes are mounted under /api. LLM/embedding/FAISS work runs in a worker
thread so the event loop stays responsive. Chat responses stream via SSE.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import shutil
import tempfile
from contextlib import asynccontextmanager
from pathlib import Path
from typing import AsyncIterator

import uvicorn
from fastapi import APIRouter, FastAPI, File, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

import config
from ingestion import ingest_pdf
from rag import ChatMessage, RagPipeline

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)
logger = logging.getLogger("doctalk")

pipeline = RagPipeline()


@asynccontextmanager
async def lifespan(_: FastAPI):
    logger.info("Loading models…")
    await run_in_threadpool(pipeline.load)
    logger.info("Models loaded.")
    try:
        yield
    finally:
        logger.info("Shutting down.")
        pipeline.shutdown()


app = FastAPI(lifespan=lifespan, title="doctalk")

app.add_middleware(
    CORSMiddleware,
    allow_origins=config.ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- request/response models ----------

class HistoryItem(BaseModel):
    role: str = Field(pattern="^(user|assistant)$")
    content: str


class ChatRequest(BaseModel):
    message: str
    history: list[HistoryItem] = Field(default_factory=list)
    doc: str | None = None  # optional filter to a single document


class StatusResponse(BaseModel):
    documents: list[str]
    current_doc: str | None
    reranker: bool


class UploadResponse(BaseModel):
    status: str
    filename: str
    chunks: int


class DeleteResponse(BaseModel):
    status: str
    documents: list[str]


# ---------- routes ----------

api = APIRouter(prefix="/api")


@api.get("/status", response_model=StatusResponse)
async def get_status() -> StatusResponse:
    return StatusResponse(
        documents=list(pipeline.documents),
        current_doc=pipeline.documents[-1] if pipeline.documents else None,
        reranker=pipeline.reranker is not None,
    )


@api.post("/upload", response_model=UploadResponse)
async def upload_pdf(file: UploadFile = File(...)) -> UploadResponse:
    if not file.filename:
        raise HTTPException(status_code=400, detail="Missing filename")

    safe_name = _safe_filename(file.filename)
    if not safe_name.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only .pdf uploads are supported")
    if file.content_type and file.content_type not in {"application/pdf", "application/octet-stream"}:
        raise HTTPException(status_code=400, detail=f"Unexpected content-type: {file.content_type}")

    max_bytes = config.MAX_UPLOAD_MB * 1024 * 1024

    # Stream to a temp file so we never hold the whole PDF in memory and can
    # reject oversize uploads mid-stream.
    tmp_fd, tmp_path = tempfile.mkstemp(prefix="upload_", suffix=".pdf")
    written = 0
    try:
        with os.fdopen(tmp_fd, "wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    raise HTTPException(
                        status_code=413,
                        detail=f"File exceeds {config.MAX_UPLOAD_MB} MB limit",
                    )
                out.write(chunk)

        if written == 0:
            raise HTTPException(status_code=400, detail="Empty file")

        chunks = await run_in_threadpool(ingest_pdf, tmp_path, safe_name, pipeline)
        if chunks == 0:
            raise HTTPException(status_code=422, detail="Could not extract text from PDF")

        return UploadResponse(status="success", filename=safe_name, chunks=chunks)
    finally:
        try:
            os.unlink(tmp_path)
        except FileNotFoundError:
            pass


@api.delete("/documents/{name}", response_model=DeleteResponse)
async def delete_document(name: str) -> DeleteResponse:
    safe = _safe_filename(name)
    removed = await run_in_threadpool(pipeline.remove_document, safe)
    if not removed:
        raise HTTPException(status_code=404, detail="Document not found")
    return DeleteResponse(status="removed", documents=list(pipeline.documents))


@api.post("/chat")
async def chat(request: ChatRequest):
    query = request.message.strip()
    if not query:
        raise HTTPException(status_code=400, detail="Empty message")
    if pipeline.vector_store is None:
        raise HTTPException(status_code=409, detail="No documents indexed yet")

    history = [ChatMessage(role=h.role, content=h.content) for h in request.history]

    return StreamingResponse(
        _chat_stream(query, history, request.doc),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


# ---------- streaming helpers ----------

async def _chat_stream(
    query: str, history: list[ChatMessage], doc: str | None
) -> AsyncIterator[bytes]:
    try:
        chunks = await run_in_threadpool(pipeline.retrieve, query, doc)
    except Exception as exc:  # noqa: BLE001
        logger.exception("retrieval failed")
        yield _sse("error", {"message": f"retrieval failed: {exc}"})
        return

    if not chunks:
        yield _sse("citations", [])
        yield _sse(
            "token",
            {"text": "I couldn't find anything relevant in the indexed documents."},
        )
        yield _sse("done", {})
        return

    prompt, citations = pipeline.build_prompt(query, chunks, history=history)
    yield _sse("citations", [c.to_dict() for c in citations])

    loop = asyncio.get_event_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()

    def producer() -> None:
        try:
            for piece in pipeline.stream_completion(prompt):
                loop.call_soon_threadsafe(queue.put_nowait, piece)
        except Exception as exc:  # noqa: BLE001
            logger.exception("generation failed")
            loop.call_soon_threadsafe(queue.put_nowait, f"\n[error: {exc}]")
        finally:
            loop.call_soon_threadsafe(queue.put_nowait, None)

    task = asyncio.create_task(asyncio.to_thread(producer))
    try:
        while True:
            piece = await queue.get()
            if piece is None:
                break
            yield _sse("token", {"text": piece})
        yield _sse("done", {})
    finally:
        await task


def _sse(event: str, data) -> bytes:
    payload = json.dumps(data, ensure_ascii=False)
    return f"event: {event}\ndata: {payload}\n\n".encode("utf-8")


# ---------- utilities ----------

def _safe_filename(name: str) -> str:
    base = Path(name).name  # strip any path components
    base = base.replace("\x00", "")
    if not base or base in {".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid filename")
    return base


app.include_router(api)


@app.get("/")
def read_root():
    return {"status": "ok", "service": "doctalk"}


if __name__ == "__main__":
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
