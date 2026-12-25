from __future__ import annotations

import hashlib
import math
import re
from collections import Counter
from typing import Any, Mapping, Sequence

from .base import (
    ChatMessage,
    ChatModel,
    ChatResponse,
    EmbeddingInputType,
    EmbeddingModel,
    EmbeddingResponse,
    ModelUsage,
    OcrBlock,
    OcrModel,
    OcrResult,
    RerankCandidate,
    RerankItem,
    RerankModel,
    RerankResult,
)


def lexical_tokens(text: str) -> list[str]:
    normalized = text.casefold()
    latin = re.findall(r"[a-z0-9_./-]+", normalized)
    chinese_runs = re.findall(r"[\u3400-\u9fff]+", normalized)
    chinese: list[str] = []
    for run in chinese_runs:
        chinese.extend(run[index : index + 2] for index in range(max(1, len(run) - 1)))
        chinese.extend(run)
    return latin + chinese


class DeterministicEmbeddingModel(EmbeddingModel):
    provider = "mock"

    def __init__(self, *, dimension: int = 64, model: str = "mock-hash-embedding"):
        if dimension < 8:
            raise ValueError("Mock embedding dimension must be at least 8")
        self.dimension = dimension
        self.model = model

    async def embed(
        self, texts: Sequence[str], *, input_type: EmbeddingInputType
    ) -> EmbeddingResponse:
        vectors: list[tuple[float, ...]] = []
        for text in texts:
            values = [0.0] * self.dimension
            tokens = lexical_tokens(text) or [text]
            for token in tokens:
                digest = hashlib.sha256(token.encode("utf-8")).digest()
                slot = int.from_bytes(digest[:4], "big") % self.dimension
                sign = 1.0 if digest[4] & 1 else -1.0
                values[slot] += sign
            norm = math.sqrt(sum(value * value for value in values)) or 1.0
            vectors.append(tuple(value / norm for value in values))
        estimated_tokens = sum(max(1, len(text) // 4) for text in texts)
        return EmbeddingResponse(
            tuple(vectors),
            self.model,
            self.dimension if vectors else 0,
            ModelUsage(estimated_tokens, 0, estimated_tokens, True),
            "mock-embedding",
        )


class DeterministicRerankModel(RerankModel):
    provider = "mock"

    def __init__(self, *, model: str = "mock-lexical-rerank") -> None:
        self.model = model

    async def rerank(
        self,
        query: str,
        candidates: Sequence[RerankCandidate],
        *,
        top_n: int | None = None,
    ) -> RerankResult:
        query_counts = Counter(lexical_tokens(query))
        scored: list[tuple[int, float]] = []
        for index, candidate in enumerate(candidates):
            counts = Counter(lexical_tokens(candidate.text))
            overlap = sum(min(value, counts[token]) for token, value in query_counts.items())
            denominator = max(1, sum(query_counts.values()))
            score = overlap / denominator
            scored.append((index, score))
        scored.sort(key=lambda value: (-value[1], value[0]))
        limit = min(top_n or len(scored), len(scored))
        return RerankResult(
            tuple(
                RerankItem(
                    candidates[index].chunk_id,
                    score,
                    rank,
                    index,
                    candidates[index].metadata,
                )
                for rank, (index, score) in enumerate(scored[:limit], start=1)
            ),
            self.model,
            "mock-rerank",
        )


class DeterministicChatModel(ChatModel):
    provider = "mock"

    def __init__(self, *, model: str = "mock-grounded-chat") -> None:
        self.model = model

    async def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        temperature: float = 0.1,
        max_tokens: int | None = None,
        extra: Mapping[str, Any] | None = None,
    ) -> ChatResponse:
        prompt = "\n".join(message.content for message in messages)
        sources = re.findall(
            r"(?ms)^\[(S\d+)\]\s*(.*?)(?=^\[S\d+\]\s|\Z)", prompt
        )
        if sources:
            source_id, content = sources[0]
            content = content.strip()[:240]
            answer = f"根据已检索到的知识：{content} [{source_id}]"
        else:
            answer = "当前知识库中没有足够信息回答这个问题。"
        prompt_tokens = max(1, len(prompt) // 4)
        completion_tokens = max(1, len(answer) // 4)
        return ChatResponse(
            answer,
            self.model,
            "stop",
            ModelUsage(
                prompt_tokens,
                completion_tokens,
                prompt_tokens + completion_tokens,
                True,
            ),
            "mock-chat",
            self.model,
            {"deterministic": True},
        )


class DeterministicOcrModel(OcrModel):
    provider = "mock"

    def __init__(self, *, model: str = "mock-ocr") -> None:
        self.model = model

    async def recognize(
        self,
        image: bytes,
        *,
        mime_type: str,
        prompt: str | None = None,
    ) -> OcrResult:
        digest = hashlib.sha256(image).hexdigest()[:12]
        text = f"模拟 OCR 文本（图像校验码：{digest}）"
        return OcrResult(
            text,
            (OcrBlock("paragraph", text, confidence=1.0),),
            self.model,
            "mock-ocr",
            {"deterministic": True, "mime_type": mime_type},
        )
