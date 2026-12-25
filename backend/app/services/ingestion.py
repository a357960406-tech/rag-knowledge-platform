from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Sequence

from app.providers.base import EmbeddingModel, ModelUsage

from .chunking import KnowledgeChunk, StructureAwareChunker
from .document_processing import DocumentProcessingService
from .document_types import ParsedDocument


@dataclass(slots=True, frozen=True)
class IngestionArtifact:
    document: ParsedDocument
    chunks: tuple[KnowledgeChunk, ...]
    vectors: tuple[tuple[float, ...], ...]
    embedding_model: str
    vector_dimension: int
    embedding_usage: ModelUsage


class KnowledgeIngestionService:
    """Parse, chunk and embed a file; persistence/index writes stay with workers."""

    def __init__(
        self,
        *,
        document_processor: DocumentProcessingService,
        chunker: StructureAwareChunker,
        embedding_model: EmbeddingModel,
        embedding_batch_size: int = 10,
    ) -> None:
        if embedding_batch_size < 1:
            raise ValueError("embedding_batch_size must be positive")
        self.document_processor = document_processor
        self.chunker = chunker
        self.embedding_model = embedding_model
        self.embedding_batch_size = embedding_batch_size

    async def process_file(
        self,
        path: str | Path,
        *,
        document_id: str | None = None,
        document_version: str = "1",
    ) -> IngestionArtifact:
        document = await self.document_processor.process_file(
            path, document_id=document_id
        )
        return await self._embed_document(document, document_version=document_version)

    async def process_bytes(
        self,
        data: bytes,
        *,
        filename: str,
        document_id: str | None = None,
        document_version: str = "1",
    ) -> IngestionArtifact:
        document = await self.document_processor.process_bytes(
            data, filename=filename, document_id=document_id
        )
        return await self._embed_document(document, document_version=document_version)

    async def _embed_document(
        self, document: ParsedDocument, *, document_version: str
    ) -> IngestionArtifact:
        chunks = self.chunker.split(document, document_version=document_version)
        vectors: list[tuple[float, ...]] = []
        dimension = 0
        prompt_tokens = completion_tokens = total_tokens = 0
        estimated = False
        model_name = self.embedding_model.model
        for start in range(0, len(chunks), self.embedding_batch_size):
            batch = chunks[start : start + self.embedding_batch_size]
            result = await self.embedding_model.embed(
                [chunk.content for chunk in batch], input_type="document"
            )
            if len(result.vectors) != len(batch):
                raise RuntimeError(
                    f"Embedding returned {len(result.vectors)} vectors for {len(batch)} chunks"
                )
            if dimension and result.dimension != dimension:
                raise RuntimeError(
                    f"Embedding dimension changed from {dimension} to {result.dimension}"
                )
            dimension = result.dimension
            model_name = result.model
            vectors.extend(result.vectors)
            prompt_tokens += result.usage.prompt_tokens
            completion_tokens += result.usage.completion_tokens
            total_tokens += result.usage.total_tokens
            estimated = estimated or result.usage.estimated
        return IngestionArtifact(
            document,
            chunks,
            tuple(vectors),
            model_name,
            dimension,
            ModelUsage(prompt_tokens, completion_tokens, total_tokens, estimated),
        )
