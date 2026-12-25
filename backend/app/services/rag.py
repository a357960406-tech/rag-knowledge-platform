from __future__ import annotations

import math
import re
import time
import uuid
from abc import ABC, abstractmethod
from collections import Counter
from dataclasses import asdict, dataclass, field, replace
from typing import Any, AsyncIterator, Literal, Mapping, Sequence

from app.providers.base import (
    ChatMessage,
    ChatModel,
    EmbeddingModel,
    ModelUsage,
    ProviderError,
    RerankCandidate,
    RerankModel,
)
from app.providers.mock import DeterministicEmbeddingModel, lexical_tokens

from .chunking import KnowledgeChunk, estimate_tokens


@dataclass(slots=True, frozen=True)
class RetrievedChunk:
    chunk_id: str
    document_id: str
    filename: str
    content: str
    score: float
    knowledge_base_id: str | None = None
    heading_path: tuple[str, ...] = ()
    dense_score: float | None = None
    keyword_score: float | None = None
    fused_score: float | None = None
    rerank_score: float | None = None
    metadata: Mapping[str, Any] = field(default_factory=dict)


class Retriever(ABC):
    @abstractmethod
    async def retrieve(
        self,
        query: str,
        *,
        knowledge_base_ids: Sequence[str] = (),
        top_k: int = 20,
    ) -> tuple[RetrievedChunk, ...]:
        raise NotImplementedError


def _cosine(left: Sequence[float], right: Sequence[float]) -> float:
    if not left or len(left) != len(right):
        return 0.0
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return dot / (left_norm * right_norm) if left_norm and right_norm else 0.0


class InMemoryHybridRetriever(Retriever):
    """Deterministic dense + keyword + RRF retriever for development and tests."""

    def __init__(
        self,
        chunks: Sequence[KnowledgeChunk | RetrievedChunk],
        *,
        default_knowledge_base_id: str | None = None,
        rrf_k: int = 60,
        embedding_model: EmbeddingModel | None = None,
        vectors: Sequence[Sequence[float]] | None = None,
    ) -> None:
        self.rrf_k = rrf_k
        self._chunks = tuple(
            self._normalize(chunk, default_knowledge_base_id) for chunk in chunks
        )
        self._embedding = embedding_model or DeterministicEmbeddingModel(dimension=64)
        self._vectors = tuple(tuple(vector) for vector in vectors) if vectors is not None else None
        if self._vectors is not None and len(self._vectors) != len(self._chunks):
            raise ValueError("Embedding 向量数量与片段数量不一致")

    @staticmethod
    def _normalize(
        chunk: KnowledgeChunk | RetrievedChunk, default_kb: str | None
    ) -> RetrievedChunk:
        if isinstance(chunk, RetrievedChunk):
            return chunk
        return RetrievedChunk(
            chunk.chunk_id,
            chunk.document_id,
            chunk.filename,
            chunk.content,
            0.0,
            str(chunk.metadata.get("knowledge_base_id") or default_kb)
            if chunk.metadata.get("knowledge_base_id") or default_kb
            else None,
            chunk.heading_path,
            metadata={
                **dict(chunk.metadata),
                "token_count": chunk.token_count,
                "anchors": [asdict(anchor) for anchor in chunk.anchors],
            },
        )

    async def retrieve(
        self,
        query: str,
        *,
        knowledge_base_ids: Sequence[str] = (),
        top_k: int = 20,
    ) -> tuple[RetrievedChunk, ...]:
        if top_k < 1 or not query.strip():
            return ()
        allowed = set(knowledge_base_ids)
        indexed = [
            (index, chunk)
            for index, chunk in enumerate(self._chunks)
            if not allowed or chunk.knowledge_base_id in allowed
        ]
        if not indexed:
            return ()
        query_tokens = Counter(lexical_tokens(query))
        texts = [chunk.content for _, chunk in indexed]
        query_vector = (await self._embedding.embed([query], input_type="query")).vectors[0]
        doc_vectors = tuple(self._vectors[index] for index, _ in indexed) if self._vectors is not None else (await self._embedding.embed(texts, input_type="document")).vectors
        dense_scores: dict[int, float] = {}
        keyword_scores: dict[int, float] = {}
        for local_index, ((global_index, chunk), vector) in enumerate(
            zip(indexed, doc_vectors, strict=True)
        ):
            counts = Counter(lexical_tokens(chunk.content))
            overlap = sum(
                min(query_count, counts[token])
                for token, query_count in query_tokens.items()
            )
            if len(query_vector) != len(vector):
                raise ValueError("查询向量与索引向量维度不一致，请重新构建索引")
            if overlap:
                keyword_scores[global_index] = overlap / max(1, sum(query_tokens.values()))
            score = _cosine(query_vector, vector)
            if score > 0 and (overlap or not isinstance(self._embedding, DeterministicEmbeddingModel)):
                dense_scores[global_index] = score
        if not keyword_scores and not dense_scores:
            return ()
        dense_rank = {
            index: rank
            for rank, (index, _) in enumerate(
                sorted(dense_scores.items(), key=lambda item: (-item[1], item[0])),
                start=1,
            )
        }
        keyword_rank = {
            index: rank
            for rank, (index, _) in enumerate(
                sorted(keyword_scores.items(), key=lambda item: (-item[1], item[0])),
                start=1,
            )
        }
        fused: list[RetrievedChunk] = []
        for index in keyword_scores.keys() | dense_scores.keys():
            rrf = 1 / (self.rrf_k + keyword_rank[index]) if index in keyword_rank else 0.0
            if index in dense_rank:
                rrf += 1 / (self.rrf_k + dense_rank[index])
            source = self._chunks[index]
            fused.append(
                replace(
                    source,
                    score=rrf,
                    dense_score=dense_scores.get(index),
                    keyword_score=keyword_scores.get(index),
                    fused_score=rrf,
                )
            )
        fused.sort(key=lambda chunk: (-chunk.score, chunk.chunk_id))
        return tuple(fused[:top_k])


@dataclass(slots=True, frozen=True)
class RAGRequest:
    query: str
    knowledge_base_ids: tuple[str, ...] = ()
    history: tuple[ChatMessage, ...] = ()
    recall_count: int = 20
    result_count: int = 6
    context_token_budget: int = 4000
    min_relevance_score: float = 0.0
    use_rerank: bool = True
    system_prompt: str = ""

    def __post_init__(self) -> None:
        if not self.query.strip():
            raise ValueError("query cannot be empty")
        if self.recall_count < 1 or self.result_count < 1:
            raise ValueError("recall_count and result_count must be positive")
        if self.context_token_budget < 100:
            raise ValueError("context_token_budget must be at least 100")


@dataclass(slots=True, frozen=True)
class Citation:
    source_id: str
    chunk_id: str
    document_id: str
    filename: str
    snippet: str
    score: float
    heading_path: tuple[str, ...] = ()
    metadata: Mapping[str, Any] = field(default_factory=dict)


@dataclass(slots=True, frozen=True)
class RAGTimings:
    retrieval_ms: float = 0.0
    rerank_ms: float = 0.0
    generation_ms: float = 0.0
    first_token_ms: float | None = None
    total_ms: float = 0.0


@dataclass(slots=True, frozen=True)
class RAGAnswer:
    trace_id: str
    answer: str
    citations: tuple[Citation, ...]
    usage: ModelUsage
    timings: RAGTimings
    model: str
    rerank_fallback: bool = False
    retrieved_count: int = 0
    metadata: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True, frozen=True)
class RAGStreamEvent:
    event: Literal["status", "sources", "delta", "done"]
    data: Any


@dataclass(slots=True)
class _PreparedRAG:
    selected: tuple[RetrievedChunk, ...]
    citations: tuple[Citation, ...]
    messages: tuple[ChatMessage, ...]
    retrieval_ms: float
    rerank_ms: float
    retrieved_count: int
    rerank_fallback: bool
    rerank_error: str | None = None
    trace: dict[str, Any] = field(default_factory=dict)


INSUFFICIENT_EVIDENCE_ANSWER = "当前知识库中没有足够信息回答这个问题。"


class RAGService:
    """Deterministic two-step RAG orchestration with server-owned citations."""

    def __init__(
        self,
        *,
        retriever: Retriever,
        chat_model: ChatModel,
        rerank_model: RerankModel | None = None,
        allow_rerank_fallback: bool = True,
    ) -> None:
        self.retriever = retriever
        self.chat_model = chat_model
        self.rerank_model = rerank_model
        self.allow_rerank_fallback = allow_rerank_fallback

    async def answer(self, request: RAGRequest) -> RAGAnswer:
        started = time.perf_counter()
        trace_id = uuid.uuid4().hex
        prepared = await self._prepare(request)
        if not prepared.selected:
            total_ms = (time.perf_counter() - started) * 1000
            return RAGAnswer(
                trace_id,
                INSUFFICIENT_EVIDENCE_ANSWER,
                (),
                ModelUsage(),
                RAGTimings(
                    prepared.retrieval_ms,
                    prepared.rerank_ms,
                    total_ms=total_ms,
                ),
                self.chat_model.model,
                prepared.rerank_fallback,
                prepared.retrieved_count,
                {"rerank_error": prepared.rerank_error, "trace": prepared.trace},
            )
        generation_started = time.perf_counter()
        response = await self.chat_model.complete(prepared.messages, temperature=0.1)
        generation_ms = (time.perf_counter() - generation_started) * 1000
        answer, citations = self._validate_sources(response.content, prepared.citations)
        total_ms = (time.perf_counter() - started) * 1000
        return RAGAnswer(
            trace_id,
            answer,
            citations,
            response.usage,
            RAGTimings(
                prepared.retrieval_ms,
                prepared.rerank_ms,
                generation_ms,
                generation_ms,
                total_ms,
            ),
            response.resolved_model or response.model,
            prepared.rerank_fallback,
            prepared.retrieved_count,
            {
                "request_id": response.request_id,
                "rerank_error": prepared.rerank_error,
                "trace": {**prepared.trace, "model_output": response.content},
                **dict(response.provider_metadata),
            },
        )

    async def stream(self, request: RAGRequest) -> AsyncIterator[RAGStreamEvent]:
        started = time.perf_counter()
        trace_id = uuid.uuid4().hex
        yield RAGStreamEvent("status", {"stage": "retrieving", "trace_id": trace_id})
        prepared = await self._prepare(request)
        yield RAGStreamEvent("sources", prepared.citations)
        if not prepared.selected:
            total_ms = (time.perf_counter() - started) * 1000
            answer = RAGAnswer(
                trace_id,
                INSUFFICIENT_EVIDENCE_ANSWER,
                (),
                ModelUsage(),
                RAGTimings(
                    prepared.retrieval_ms,
                    prepared.rerank_ms,
                    total_ms=total_ms,
                ),
                self.chat_model.model,
                prepared.rerank_fallback,
                prepared.retrieved_count,
            )
            yield RAGStreamEvent("delta", INSUFFICIENT_EVIDENCE_ANSWER)
            yield RAGStreamEvent("done", answer)
            return

        generation_started = time.perf_counter()
        first_token_ms: float | None = None
        parts: list[str] = []
        usage = ModelUsage()
        request_id: str | None = None
        resolved_model = self.chat_model.model
        async for event in self.chat_model.stream(prepared.messages, temperature=0.1):
            if event.delta:
                if first_token_ms is None:
                    first_token_ms = (time.perf_counter() - generation_started) * 1000
                parts.append(event.delta)
                yield RAGStreamEvent("delta", event.delta)
            if event.usage is not None:
                usage = event.usage
            request_id = event.request_id or request_id
            resolved_model = event.resolved_model or resolved_model
        generation_ms = (time.perf_counter() - generation_started) * 1000
        content, citations = self._validate_sources("".join(parts), prepared.citations)
        total_ms = (time.perf_counter() - started) * 1000
        yield RAGStreamEvent(
            "done",
            RAGAnswer(
                trace_id,
                content,
                citations,
                usage,
                RAGTimings(
                    prepared.retrieval_ms,
                    prepared.rerank_ms,
                    generation_ms,
                    first_token_ms,
                    total_ms,
                ),
                resolved_model,
                prepared.rerank_fallback,
                prepared.retrieved_count,
                {"request_id": request_id, "rerank_error": prepared.rerank_error},
            ),
        )

    async def _prepare(self, request: RAGRequest) -> _PreparedRAG:
        retrieval_started = time.perf_counter()
        retrieved = await self.retriever.retrieve(
            request.query,
            knowledge_base_ids=request.knowledge_base_ids,
            top_k=request.recall_count,
        )
        retrieval_ms = (time.perf_counter() - retrieval_started) * 1000
        eligible = tuple(chunk for chunk in retrieved if chunk.score >= request.min_relevance_score)
        rerank_ms = 0.0
        rerank_fallback = False
        rerank_error: str | None = None
        ranked = eligible
        if request.use_rerank and self.rerank_model is not None and eligible:
            started = time.perf_counter()
            try:
                result = await self.rerank_model.rerank(
                    request.query,
                    [
                        RerankCandidate(
                            chunk.chunk_id, chunk.content, chunk.metadata
                        )
                        for chunk in eligible
                    ],
                    top_n=min(request.result_count, len(eligible)),
                )
                if not result.items:
                    raise ValueError("Rerank 未返回有效结果")
                by_id = {chunk.chunk_id: chunk for chunk in eligible}
                seen: set[str] = set()
                reranked: list[RetrievedChunk] = []
                for item in result.items:
                    if item.chunk_id not in by_id or item.chunk_id in seen:
                        continue
                    seen.add(item.chunk_id)
                    reranked.append(
                        replace(
                            by_id[item.chunk_id],
                            score=item.score,
                            rerank_score=item.score,
                        )
                    )
                if not reranked:
                    raise ValueError("Rerank 结果未匹配任何候选片段")
                ranked = tuple(reranked)
            except (ProviderError, RuntimeError, ValueError) as exc:
                if not self.allow_rerank_fallback:
                    raise
                rerank_fallback = True
                rerank_error = str(exc)
                ranked = eligible
            rerank_ms = (time.perf_counter() - started) * 1000
        expanded = []
        seen_parents: set[str] = set()
        for chunk in ranked:
            parent_id = chunk.metadata.get("parent_id")
            parent_content = chunk.metadata.get("parent_content")
            if parent_id and parent_content:
                if parent_id in seen_parents:
                    continue
                seen_parents.add(str(parent_id))
                chunk = replace(chunk, content=str(parent_content), metadata={**chunk.metadata, "token_count": estimate_tokens(str(parent_content))})
            expanded.append(chunk)
        selected = self._select_context(expanded, request.result_count, request.context_token_budget)
        citations = tuple(
            Citation(
                f"S{index}",
                chunk.chunk_id,
                chunk.document_id,
                chunk.filename,
                chunk.content[:300],
                chunk.score,
                chunk.heading_path,
                chunk.metadata,
            )
            for index, chunk in enumerate(selected, start=1)
        )
        messages = self._messages(request, selected)
        return _PreparedRAG(
            selected,
            citations,
            messages,
            retrieval_ms,
            rerank_ms,
            len(retrieved),
            rerank_fallback,
            rerank_error,
            {
                "retrieved": [asdict(chunk) for chunk in retrieved],
                "reranked": [asdict(chunk) for chunk in ranked],
                "selected": [asdict(chunk) for chunk in selected],
                "messages": [message.as_dict() for message in messages] if selected else [],
                "rerank_requested": request.use_rerank,
                "rerank_fallback": rerank_fallback,
                "rerank_error": rerank_error,
            },
        )

    @staticmethod
    def _select_context(
        ranked: Sequence[RetrievedChunk], result_count: int, token_budget: int
    ) -> tuple[RetrievedChunk, ...]:
        selected: list[RetrievedChunk] = []
        used = 0
        for chunk in ranked:
            tokens = int(chunk.metadata.get("token_count") or estimate_tokens(chunk.content))
            if selected and used + tokens > token_budget:
                continue
            selected.append(chunk)
            used += tokens
            if len(selected) >= result_count or used >= token_budget:
                break
        return tuple(selected)

    @staticmethod
    def _messages(
        request: RAGRequest, selected: Sequence[RetrievedChunk]
    ) -> tuple[ChatMessage, ...]:
        system = ChatMessage(
            "system",
            "你是企业知识库问答助手。只能根据给定来源回答。"
            "每个事实后使用 [S1] 这样的来源编号；不得编造来源。"
            f"证据不足时只回答：{INSUFFICIENT_EVIDENCE_ANSWER}"
            + (f"\n补充要求：{request.system_prompt}" if request.system_prompt.strip() else ""),
        )
        context = "\n\n".join(
            f"[S{index}] {chunk.content}" for index, chunk in enumerate(selected, start=1)
        )
        user = ChatMessage(
            "user", f"问题：{request.query}\n\n可用来源：\n{context}"
        )
        # Keep only a bounded recent history; source context belongs to this turn.
        return (system, *request.history[-6:], user)

    @staticmethod
    def _validate_sources(
        answer: str, citations: Sequence[Citation]
    ) -> tuple[str, tuple[Citation, ...]]:
        allowed = {citation.source_id: citation for citation in citations}
        used: list[str] = []

        def replace_marker(match: re.Match[str]) -> str:
            source_id = match.group(1)
            if source_id not in allowed:
                return ""
            if source_id not in used:
                used.append(source_id)
            return f"[{source_id}]"

        cleaned = re.sub(r"\[(S\d+)\]", replace_marker, answer).strip()
        if not cleaned:
            cleaned = INSUFFICIENT_EVIDENCE_ANSWER
        if not used and cleaned != INSUFFICIENT_EVIDENCE_ANSWER:
            # The server still returns verified source cards; it never trusts a
            # filename or URL produced by the LLM.
            used = [citation.source_id for citation in citations]
        return cleaned, tuple(allowed[source_id] for source_id in used)
