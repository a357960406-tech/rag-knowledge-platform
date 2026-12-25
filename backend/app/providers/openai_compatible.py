from __future__ import annotations

from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence
from urllib.parse import urljoin

from .base import (
    ChatMessage,
    ChatModel,
    ChatResponse,
    ChatStreamEvent,
    EmbeddingInputType,
    EmbeddingModel,
    EmbeddingResponse,
    ModelUsage,
    ProviderError,
    RerankCandidate,
    RerankItem,
    RerankModel,
    RerankResult,
)
from .transport import HttpxJsonTransport, JsonTransport


@dataclass(slots=True, frozen=True)
class OpenAIEndpoint:
    provider: str
    base_url: str
    api_key: str
    model: str
    path: str
    timeout: float = 60.0
    headers: Mapping[str, str] = field(default_factory=dict)
    default_body: Mapping[str, Any] = field(default_factory=dict)

    @property
    def url(self) -> str:
        if self.path.startswith("http://") or self.path.startswith("https://"):
            return self.path
        return urljoin(self.base_url.rstrip("/") + "/", self.path.lstrip("/"))

    def request_headers(self) -> dict[str, str]:
        return {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            **dict(self.headers),
        }


def _usage(value: Any, *, estimated: bool = False) -> ModelUsage:
    raw = value if isinstance(value, Mapping) else {}
    prompt = int(raw.get("prompt_tokens") or raw.get("input_tokens") or 0)
    completion = int(raw.get("completion_tokens") or raw.get("output_tokens") or 0)
    total = int(raw.get("total_tokens") or prompt + completion)
    return ModelUsage(prompt, completion, total, estimated)


def _estimated_usage(messages: Sequence[ChatMessage], content: str) -> ModelUsage:
    prompt = max(1, sum(len(message.content) for message in messages) // 4)
    completion = max(1, len(content) // 4)
    return ModelUsage(prompt, completion, prompt + completion, True)


def _request_id(payload: Mapping[str, Any], headers: Mapping[str, str]) -> str | None:
    return (
        str(payload.get("id"))
        if payload.get("id")
        else headers.get("x-request-id") or headers.get("request-id")
    )


class OpenAICompatibleChatModel(ChatModel):
    def __init__(
        self, endpoint: OpenAIEndpoint, *, transport: JsonTransport | None = None
    ) -> None:
        self.endpoint = endpoint
        self.provider = endpoint.provider
        self.model = endpoint.model
        self.transport = transport or HttpxJsonTransport()

    def _body(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float,
        max_tokens: int | None,
        extra: Mapping[str, Any] | None,
        stream: bool,
    ) -> dict[str, Any]:
        body: dict[str, Any] = {
            **dict(self.endpoint.default_body),
            "model": self.model,
            "messages": [message.as_dict() for message in messages],
            "temperature": temperature,
        }
        if max_tokens is not None:
            body["max_tokens"] = max_tokens
        if stream:
            body.update({"stream": True, "stream_options": {"include_usage": True}})
        if extra:
            body.update(
                {
                    key: value
                    for key, value in extra.items()
                    if key not in {"model", "messages", "stream", "stream_options"}
                }
            )
        return body

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> ChatResponse:
        payload, headers = await self.transport.request_json(
            "POST",
            self.endpoint.url,
            headers=self.endpoint.request_headers(),
            json_body=self._body(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                extra=extra,
                stream=False,
            ),
            timeout=self.endpoint.timeout,
        )
        try:
            choice = payload["choices"][0]
            content = choice["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise ProviderError(
                "模型响应缺少 choices[0].message.content",
                provider=self.provider,
                capability="llm",
                request_id=_request_id(payload, headers),
            ) from exc
        if isinstance(content, list):
            content = "".join(
                str(part.get("text", "")) if isinstance(part, Mapping) else str(part)
                for part in content
            )
        usage = (
            _usage(payload["usage"])
            if payload.get("usage")
            else _estimated_usage(messages, str(content or ""))
        )
        return ChatResponse(
            content=str(content or ""),
            model=self.model,
            finish_reason=choice.get("finish_reason"),
            usage=usage,
            request_id=_request_id(payload, headers),
            resolved_model=str(payload.get("model") or self.model),
            provider_metadata={
                key: payload[key]
                for key in ("provider", "system_fingerprint")
                if key in payload
            },
        )

    async def stream(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> AsyncIterator[ChatStreamEvent]:
        parts: list[str] = []
        received_usage = False
        async for payload in self.transport.stream_sse(
            "POST",
            self.endpoint.url,
            headers=self.endpoint.request_headers(),
            json_body=self._body(
                messages,
                temperature=temperature,
                max_tokens=max_tokens,
                extra=extra,
                stream=True,
            ),
            timeout=self.endpoint.timeout,
        ):
            choices = payload.get("choices") or []
            choice = choices[0] if choices else {}
            delta = choice.get("delta") or {}
            content = delta.get("content") or ""
            if isinstance(content, list):
                content = "".join(
                    str(part.get("text", ""))
                    for part in content
                    if isinstance(part, Mapping)
                )
            usage = _usage(payload["usage"]) if payload.get("usage") else None
            if content:
                parts.append(str(content))
            received_usage = received_usage or usage is not None
            yield ChatStreamEvent(
                delta=str(content),
                finish_reason=choice.get("finish_reason"),
                usage=usage,
                request_id=str(payload.get("id")) if payload.get("id") else None,
                resolved_model=str(payload.get("model")) if payload.get("model") else None,
            )
        if not received_usage:
            yield ChatStreamEvent(usage=_estimated_usage(messages, "".join(parts)))


class OpenAICompatibleEmbeddingModel(EmbeddingModel):
    def __init__(
        self,
        endpoint: OpenAIEndpoint,
        *,
        transport: JsonTransport | None = None,
        input_type_field: str | None = None,
    ) -> None:
        self.endpoint = endpoint
        self.provider = endpoint.provider
        self.model = endpoint.model
        self.transport = transport or HttpxJsonTransport()
        self.input_type_field = input_type_field

    async def embed(
        self, texts: Sequence[str], *, input_type: EmbeddingInputType
    ) -> EmbeddingResponse:
        if not texts:
            return EmbeddingResponse((), self.model, 0)
        body: dict[str, Any] = {
            **dict(self.endpoint.default_body),
            "model": self.model,
            "input": list(texts),
        }
        if self.input_type_field:
            body[self.input_type_field] = input_type
        payload, headers = await self.transport.request_json(
            "POST",
            self.endpoint.url,
            headers=self.endpoint.request_headers(),
            json_body=body,
            timeout=self.endpoint.timeout,
        )
        try:
            rows = sorted(payload["data"], key=lambda row: int(row.get("index", 0)))
            vectors = tuple(tuple(float(value) for value in row["embedding"]) for row in rows)
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderError(
                "Embedding 响应格式无效",
                provider=self.provider,
                capability="embedding",
                request_id=_request_id(payload, headers),
            ) from exc
        if len(vectors) != len(texts):
            raise ProviderError(
                f"Embedding 数量不匹配：期望 {len(texts)}，得到 {len(vectors)}",
                provider=self.provider,
                capability="embedding",
                request_id=_request_id(payload, headers),
            )
        dimension = len(vectors[0]) if vectors else 0
        if any(len(vector) != dimension for vector in vectors):
            raise ProviderError(
                "Embedding 向量维度不一致",
                provider=self.provider,
                capability="embedding",
                request_id=_request_id(payload, headers),
            )
        return EmbeddingResponse(
            vectors,
            str(payload.get("model") or self.model),
            dimension,
            _usage(payload.get("usage")),
            _request_id(payload, headers),
        )


class OpenAICompatibleRerankModel(RerankModel):
    def __init__(
        self, endpoint: OpenAIEndpoint, *, transport: JsonTransport | None = None
    ) -> None:
        self.endpoint = endpoint
        self.provider = endpoint.provider
        self.model = endpoint.model
        self.transport = transport or HttpxJsonTransport()

    async def rerank(
        self,
        query: str,
        candidates: Sequence[RerankCandidate],
        *,
        top_n: int | None = None,
    ) -> RerankResult:
        if not candidates:
            return RerankResult((), self.model)
        body: dict[str, Any] = {
            **dict(self.endpoint.default_body),
            "model": self.model,
            "query": query,
            "documents": [candidate.text for candidate in candidates],
            "top_n": min(top_n or len(candidates), len(candidates)),
        }
        payload, headers = await self.transport.request_json(
            "POST",
            self.endpoint.url,
            headers=self.endpoint.request_headers(),
            json_body=body,
            timeout=self.endpoint.timeout,
        )
        raw_items = payload.get("results") or payload.get("data") or []
        items: list[RerankItem] = []
        try:
            for rank, value in enumerate(raw_items, start=1):
                index = int(value.get("index", value.get("document_index")))
                candidate = candidates[index]
                score = float(value.get("relevance_score", value.get("score", 0.0)))
                items.append(
                    RerankItem(
                        candidate.chunk_id,
                        score,
                        rank,
                        index,
                        candidate.metadata,
                    )
                )
        except (IndexError, TypeError, ValueError) as exc:
            raise ProviderError(
                "Rerank 响应格式无效",
                provider=self.provider,
                capability="rerank",
                request_id=_request_id(payload, headers),
            ) from exc
        return RerankResult(
            tuple(items),
            str(payload.get("model") or self.model),
            _request_id(payload, headers),
        )
