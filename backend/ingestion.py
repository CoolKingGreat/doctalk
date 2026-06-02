"""Document ingestion: load PDF, split into chunks, hand off to RAG pipeline."""
from __future__ import annotations

import logging
from pathlib import Path

from rag import RagPipeline, chunks_from_pdf

logger = logging.getLogger(__name__)


def ingest_pdf(pdf_path: str | Path, source_name: str, pipeline: RagPipeline) -> int:
    """Chunk a PDF and add it to the pipeline's vector store. Returns chunk count."""
    logger.info("Ingesting %s as %s", pdf_path, source_name)
    chunks = chunks_from_pdf(pdf_path)
    if not chunks:
        logger.warning("No chunks produced for %s", pdf_path)
        return 0
    added = pipeline.add_documents(chunks, source=source_name)
    logger.info("Indexed %d chunks for %s", added, source_name)
    return added
