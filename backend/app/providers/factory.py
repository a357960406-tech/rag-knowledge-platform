from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal, Mapping

from .base import ChatModel, EmbeddingModel, OcrModel, RerankModel
from .mock import (
    DeterministicChatModel,
    DeterministicEmbeddingModel,
    DeterministicOcrModel,
    DeterministicRerankModel,
)
from .openai_compatible import (
    OpenAICompatibleChatModel,
    OpenAICompatibleEmbeddingModel,
    OpenAICompatibleRerankModel,
    OpenAIEndpoint,
)
from .tongyi import (
    DEFAULT_TONGYI_BASE_URL,
    DEFAULT_TONGYI_RERANK_URL,
    TongyiQwenOcrModel,
)
from .transport import JsonTransport


ProviderName = Literal["openrouter", "aihubmix", "tongyi", "mock"]
CapabilityName = Literal["llm", "embedding", "rerank", "ocr"]


DEFAULT_BASE_URLS: dict[str, str] = {
    "openrouter": "https://openrouter.ai/api/v1",
    "aihubmix": "https://aihubmix.com/v1",
    "tongyi": DEFAULT_TONGYI_BASE_URL,
}


@dataclass(slots=True, frozen=True)
class ModelSpec:
    provider: ProviderName
    capability: CapabilityName
    model: str
    api_key: str = ""
    base_url: str | None = None
    endpoint: str | None = None
    timeout: float = 60.0
    headers: Mapping[str, str] = field(default_factory=dict)
    options: Mapping[str, Any] = field(default_factory=dict)


class ModelClientFactory:
    """Build independent capability clients from persisted model profiles."""

    def __init__(
        self,
        *,
        transport: JsonTransport | None = None,
        allow_mock_without_key: bool = True,
    ) -> None:
        self.transport = transport
        self.allow_mock_without_key = allow_mock_without_key

    def _use_mock(self, spec: ModelSpec) -> bool:
        if spec.provider == "mock":
            return True
        if not spec.api_key:
            if self.allow_mock_without_key:
                return True
            raise ValueError(f"{spec.provider} {spec.capability} API key is required")
        return False

    def _endpoint(self, spec: ModelSpec, default_path: str) -> OpenAIEndpoint:
        headers = dict(spec.headers)
        if spec.provider == "openrouter":
            # Optional attribution headers can be saved in ModelSpec.headers.
            headers.setdefault("X-Title", "Enterprise Knowledge Hub")
        if spec.provider == "tongyi" and spec.capability == "rerank":
            path = spec.endpoint or DEFAULT_TONGYI_RERANK_URL
        else:
            path = spec.endpoint or default_path
        # These keys configure our adapter and must not leak into an upstream
        # JSON payload. All other options are intentionally provider-specific.
        request_options = {
            key: value
            for key, value in spec.options.items()
            if key not in {"dimension", "input_type_field"}
        }
        return OpenAIEndpoint(
            provider=spec.provider,
            base_url=spec.base_url or DEFAULT_BASE_URLS.get(spec.provider, ""),
            api_key=spec.api_key,
            model=spec.model,
            path=path,
            timeout=spec.timeout,
            headers=headers,
            default_body=request_options,
        )

    def create_chat(self, spec: ModelSpec) -> ChatModel:
        self._check_capability(spec, "llm")
        if self._use_mock(spec):
            return DeterministicChatModel(model=spec.model or "mock-grounded-chat")
        return OpenAICompatibleChatModel(
            self._endpoint(spec, "chat/completions"), transport=self.transport
        )

    def create_embedding(self, spec: ModelSpec) -> EmbeddingModel:
        self._check_capability(spec, "embedding")
        if self._use_mock(spec):
            dimension = int(spec.options.get("dimension", 64))
            return DeterministicEmbeddingModel(
                dimension=dimension, model=spec.model or "mock-hash-embedding"
            )
        input_type_field = spec.options.get("input_type_field")
        return OpenAICompatibleEmbeddingModel(
            self._endpoint(spec, "embeddings"),
            transport=self.transport,
            input_type_field=str(input_type_field) if input_type_field else None,
        )

    def create_rerank(self, spec: ModelSpec) -> RerankModel:
        self._check_capability(spec, "rerank")
        if self._use_mock(spec):
            return DeterministicRerankModel(model=spec.model or "mock-lexical-rerank")
        return OpenAICompatibleRerankModel(
            self._endpoint(spec, "rerank"), transport=self.transport
        )

    def create_ocr(self, spec: ModelSpec) -> OcrModel:
        self._check_capability(spec, "ocr")
        if self._use_mock(spec):
            return DeterministicOcrModel(model=spec.model or "mock-ocr")
        if spec.provider != "tongyi":
            raise ValueError("1.0 only supports Tongyi Qwen-OCR for live OCR")
        return TongyiQwenOcrModel(
            api_key=spec.api_key,
            model=spec.model,
            base_url=spec.base_url or DEFAULT_TONGYI_BASE_URL,
            timeout=spec.timeout,
            transport=self.transport,
            headers=spec.headers,
        )

    @staticmethod
    def _check_capability(spec: ModelSpec, expected: CapabilityName) -> None:
        if spec.capability != expected:
            raise ValueError(
                f"Model profile capability is {spec.capability!r}, expected {expected!r}"
            )
