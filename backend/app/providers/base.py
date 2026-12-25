from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, AsyncIterator, Literal, Mapping, Sequence


MessageRole = Literal["system", "user", "assistant", "tool"]
EmbeddingInputType = Literal["query", "document"]


class ProviderError(RuntimeError):
    """Normalized model-provider error safe for service-layer handling."""

    def __init__(
        self,
        message: str,
        *,
        provider: str,
        capability: str,
        status_code: int | None = None,
        request_id: str | None = None,
        retryable: bool = False,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.capability = capability
        self.status_code = status_code
        self.request_id = request_id
        self.retryable = retryable


@dataclass(slots=True, frozen=True)
class ChatMessage:
    role: MessageRole
    content: str

    def as_dict(self) -> dict[str, str]:
        return {"role": self.role, "content": self.content}


@dataclass(slots=True, frozen=True)
class ModelUsage:
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0
    estimated: bool = False


@dataclass(slots=True, frozen=True)
class ChatResponse:
    content: str
    model: str
    finish_reason: str | None = None
    usage: ModelUsage = field(default_factory=ModelUsage)
    request_id: str | None = None
    resolved_model: str | None = None
    provider_metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class ChatStreamEvent:
    delta: str = ""
    finish_reason: str | None = None
    usage: ModelUsage | None = None
    request_id: str | None = None
    resolved_model: str | None = None


class ChatModel(ABC):
    provider: str
    model: str

    @abstractmethod
    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> ChatResponse:
        raise NotImplementedError

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[ChatStreamEvent]:
        """Portable fallback for providers that do not expose streaming."""

        result = await self.complete(
            messages, temperature=temperature, max_tokens=max_tokens, extra=extra
        )
        yield ChatStreamEvent(
            delta=result.content,
            finish_reason=result.finish_reason,
            usage=result.usage,
            request_id=result.request_id,
            resolved_model=result.resolved_model,
        )


@dataclass(slots=True, frozen=True)
class EmbeddingResponse:
    vectors: tuple[tuple[float, ...], ...]
    model: str
    dimension: int
    usage: ModelUsage = field(default_factory=ModelUsage)
    request_id: str | None = None


class EmbeddingModel(ABC):
    provider: str
    model: str

    @abstractmethod
    async def embed(
        self, texts: Sequence[str], *, input_type: EmbeddingInputType
    ) -> EmbeddingResponse:
        raise NotImplementedError


@dataclass(slots=True, frozen=True)
class RerankCandidate:
    chunk_id: str
    text: str
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class RerankItem:
    chunk_id: str
    score: float
    rank: int
    original_index: int
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class RerankResult:
    items: tuple[RerankItem, ...]
    model: str
    request_id: str | None = None


class RerankModel(ABC):
    provider: str
    model: str

    @abstractmethod
    async def rerank(
        self,
        query: str,
        candidates: Sequence[RerankCandidate],
        *,
        top_n: int | None = None,
    ) -> RerankResult:
        raise NotImplementedError


@dataclass(slots=True, frozen=True)
class OcrBlock:
    kind: Literal["heading", "paragraph", "table", "list", "unknown"]
    text: str
    confidence: float | None = None
    bbox: tuple[float, float, float, float] | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class OcrResult:
    markdown: str
    blocks: tuple[OcrBlock, ...]
    model: str
    request_id: str | None = None
    raw_metadata: Mapping[str, Any] = field(default_factory=dict)


class OcrModel(ABC):
    provider: str
    model: str

    @abstractmethod
    async def recognize(
        self,
        image: bytes,
        *,
        mime_type: str,
        prompt: str | None = None,
    ) -> OcrResult:
        raise NotImplementedError
