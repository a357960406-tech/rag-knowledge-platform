"""Database-independent domain services."""

from .chunking import ChunkConfig, KnowledgeChunk, StructureAwareChunker
from .document_processing import DocumentProcessingService
from .document_types import (
    BlockType,
    DocumentFormat,
    ParsedBlock,
    ParsedDocument,
    SourceAnchor,
)
from .ingestion import IngestionArtifact, KnowledgeIngestionService
from .rag import (
    Citation,
    InMemoryHybridRetriever,
    RAGAnswer,
    RAGRequest,
    RAGService,
    RetrievedChunk,
)

__all__ = [
    "BlockType",
    "ChunkConfig",
    "Citation",
    "DocumentFormat",
    "DocumentProcessingService",
    "InMemoryHybridRetriever",
    "IngestionArtifact",
    "KnowledgeChunk",
    "KnowledgeIngestionService",
    "ParsedBlock",
    "ParsedDocument",
    "RAGAnswer",
    "RAGRequest",
    "RAGService",
    "RetrievedChunk",
    "SourceAnchor",
    "StructureAwareChunker",
]
