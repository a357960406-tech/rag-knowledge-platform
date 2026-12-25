"""Helpers for preparing agent-specific knowledge chunks.

This module does not persist or publish an index. Callers must build a complete
replacement before switching an agent's active index.
"""

from __future__ import annotations

from typing import Any
import hashlib
import json

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import DocumentStatus, ModelCapability
from app.models import AgentIndex, Chunk, ConversationAgent, Document, KnowledgeBase
from app.services.document_processing import DocumentProcessingService
from app.services.model_runtime import default_model_config, model_factory, model_spec
from app.services.rag import RetrievedChunk
from app.storage.local import LocalObjectStorage

from app.services.chunking import ChunkConfig, KnowledgeChunk, StructureAwareChunker
from app.services.document_types import ParsedDocument


def make_agent_chunk_config(raw: dict[str, Any]) -> ChunkConfig:
    """Create the chunker's immutable configuration from validated API fields."""
    return ChunkConfig(
        strategy=raw.get("strategy", "smart"),
        max_chars=raw.get("max_chars", 1200),
        overlap_chars=raw.get("overlap_chars", 120),
        table_rows_per_chunk=raw.get("table_rows_per_chunk", 20),
        include_heading_prefix=raw.get("include_heading_prefix", True),
        regex_pattern=raw.get("regex_pattern", r"\n{2,}"),
        separators=tuple(raw.get("separators", ["。", "！", "？", "\n"])),
    )


def prepare_agent_chunks(
    document: ParsedDocument, config: ChunkConfig, *, index_version: str
) -> tuple[KnowledgeChunk, ...]:
    """Split a parsed document under a version unique to an agent index."""
    return StructureAwareChunker(config).split(document, document_version=index_version)


async def get_agent_chunks(db: Session, settings: Settings, agent: ConversationAgent) -> list[RetrievedChunk]:
    """Rebuild a complete snapshot if sources changed, then return only this agent's chunks.

    The old snapshot is left untouched until every document has been parsed successfully.
    """
    index = agent.index_snapshot
    if index is None:
        raise ValueError("Agent 尚未配置独立索引")
    documents = db.scalars(select(Document).where(
        Document.knowledge_base_id.in_(agent.knowledge_base_ids),
        Document.status == DocumentStatus.READY,
    ).order_by(Document.id)).all()
    sources = [(d.id, d.sha256, d.updated_at.isoformat(), d.knowledge_base_id) for d in documents]
    signature = hashlib.sha256(json.dumps([index.config, sorted(agent.knowledge_base_ids), sources], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    if signature != index.fingerprint:
        config = make_agent_chunk_config(index.config)
        ocr_config = default_model_config(db, ModelCapability.OCR)
        ocr = model_factory(settings).create_ocr(model_spec(ocr_config, ModelCapability.OCR, settings)) if (ocr_config and ocr_config.encrypted_api_key) or settings.allow_mock_models else None
        parser = DocumentProcessingService(ocr_model=ocr, prefer_docling=False)
        storage = LocalObjectStorage(settings.storage_root)
        rows: list[dict[str, Any]] = []
        for document in documents:
            with storage.open(document.storage_key) as source:
                data = source.read()
            parsed = await parser.process_bytes(data, filename=document.filename, document_id=document.id)
            kb = db.get(KnowledgeBase, document.knowledge_base_id)
            metadata = {"knowledge_base_id": document.knowledge_base_id, "knowledge_base_name": kb.name if kb else "企业知识库", "extension": document.extension}
            for chunk in prepare_agent_chunks(parsed, config, index_version=f"{agent.id}:{signature}"):
                rows.append({"chunk_id": chunk.chunk_id, "document_id": document.id, "filename": document.filename, "content": chunk.content, "knowledge_base_id": document.knowledge_base_id, "heading_path": list(chunk.heading_path), "metadata": {**metadata, "token_count": chunk.token_count, "content_type": chunk.content_type}})
            metadata_chunk = db.scalar(select(Chunk).where(Chunk.document_id == document.id, Chunk.content_type == "metadata"))
            if metadata_chunk:
                rows.append({"chunk_id": hashlib.sha256(f"{agent.id}:{metadata_chunk.id}".encode()).hexdigest()[:32], "document_id": document.id, "filename": document.filename, "content": metadata_chunk.content, "knowledge_base_id": document.knowledge_base_id, "heading_path": ["文档元数据"], "metadata": {**metadata, "token_count": metadata_chunk.token_count, "content_type": "metadata"}})
        index.chunks = rows
        index.fingerprint = signature
        db.flush()
    return [RetrievedChunk(**{**row, "score": 0.0, "heading_path": tuple(row["heading_path"])}) for row in index.chunks]
