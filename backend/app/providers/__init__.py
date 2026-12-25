"""Model-provider abstractions used by ingestion and RAG services.

The module deliberately contains no database or FastAPI dependencies.  API
routes can build a :class:`ModelSpec` from a stored model profile and ask the
factory for the capability-specific client they need.
"""

from .base import (
    ChatMessage,
    ChatModel,
    ChatResponse,
    EmbeddingModel,
    EmbeddingResponse,
    ModelUsage,
    OcrBlock,
    OcrModel,
    OcrResult,
    ProviderError,
    RerankCandidate,
    RerankModel,
    RerankResult,
)
from .factory import ModelClientFactory, ModelSpec
from .mock import (
    DeterministicChatModel,
    DeterministicEmbeddingModel,
    DeterministicOcrModel,
    DeterministicRerankModel,
)

__all__ = [
    "ChatMessage",
    "ChatModel",
    "ChatResponse",
    "EmbeddingModel",
    "EmbeddingResponse",
    "ModelUsage",
    "OcrBlock",
    "OcrModel",
    "OcrResult",
    "ProviderError",
    "RerankCandidate",
    "RerankModel",
    "RerankResult",
    "ModelClientFactory",
    "ModelSpec",
    "DeterministicChatModel",
    "DeterministicEmbeddingModel",
    "DeterministicOcrModel",
    "DeterministicRerankModel",
]
