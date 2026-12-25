from __future__ import annotations

import unittest
from dataclasses import replace

from app.providers.base import ProviderError, RerankCandidate, RerankModel, RerankResult
from app.providers.mock import DeterministicChatModel, DeterministicRerankModel
from app.services.chunking import KnowledgeChunk
from app.services.rag import (
    INSUFFICIENT_EVIDENCE_ANSWER,
    InMemoryHybridRetriever,
    RAGRequest,
    RAGService,
)


def chunk(chunk_id: str, content: str, *, kb: str = "kb-1") -> KnowledgeChunk:
    return KnowledgeChunk(
        chunk_id=chunk_id,
        document_id=f"doc-{chunk_id}",
        document_version="1",
        filename=f"{chunk_id}.md",
        content=content,
        content_type="text",
        token_count=max(1, len(content)),
        content_hash=chunk_id,
        metadata={"knowledge_base_id": kb},
    )


class FailingReranker(RerankModel):
    provider = "test"
    model = "failing"

    async def rerank(
        self,
        query: str,
        candidates: list[RerankCandidate],
        *,
        top_n: int | None = None,
    ) -> RerankResult:
        raise ProviderError(
            "rate limited",
            provider="test",
            capability="rerank",
            status_code=429,
            retryable=True,
        )


class RAGServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_parent_child_retrieval_expands_and_deduplicates_parent(self) -> None:
        parent = '采购审批流程：申请人提交申请。部门负责人确认后，财务复核并归档。'
        children = [
            replace(chunk('a', '采购审批流程：申请人提交申请。'), metadata={'knowledge_base_id': 'kb-1', 'parent_id': 'p1', 'parent_content': parent}),
            replace(chunk('b', '采购审批流程：部门负责人确认后财务复核。'), metadata={'knowledge_base_id': 'kb-1', 'parent_id': 'p1', 'parent_content': parent}),
        ]
        service = RAGService(retriever=InMemoryHybridRetriever(children), chat_model=DeterministicChatModel())
        answer = await service.answer(RAGRequest(query='采购审批流程', knowledge_base_ids=('kb-1',), use_rerank=False))
        self.assertEqual(len(answer.citations), 1)
        self.assertIn('财务复核并归档', answer.citations[0].snippet)

    async def test_grounded_answer_has_server_validated_citation(self) -> None:
        retriever = InMemoryHybridRetriever(
            [
                chunk("c1", "差旅报销标准为每人每天 500 元。"),
                chunk("c2", "年假按照员工司龄计算。"),
            ]
        )
        service = RAGService(
            retriever=retriever,
            chat_model=DeterministicChatModel(),
            rerank_model=DeterministicRerankModel(),
        )
        answer = await service.answer(
            RAGRequest(query="差旅报销标准是多少？", knowledge_base_ids=("kb-1",))
        )
        self.assertIn("[S1]", answer.answer)
        self.assertEqual(answer.citations[0].chunk_id, "c1")
        self.assertGreater(answer.usage.total_tokens, 0)
        self.assertFalse(answer.rerank_fallback)

    async def test_no_matching_evidence_does_not_call_hallucinated_source(self) -> None:
        service = RAGService(
            retriever=InMemoryHybridRetriever([chunk("c1", "差旅报销制度")]),
            chat_model=DeterministicChatModel(),
        )
        answer = await service.answer(RAGRequest(query="火星天气如何？"))
        self.assertEqual(answer.answer, INSUFFICIENT_EVIDENCE_ANSWER)
        self.assertEqual(answer.citations, ())

    async def test_rerank_failure_falls_back_and_is_marked(self) -> None:
        service = RAGService(
            retriever=InMemoryHybridRetriever([chunk("c1", "采购审批流程需要部门负责人确认。")]),
            chat_model=DeterministicChatModel(),
            rerank_model=FailingReranker(),
        )
        answer = await service.answer(RAGRequest(query="采购审批流程"))
        self.assertTrue(answer.rerank_fallback)
        self.assertEqual(answer.metadata["rerank_error"], "rate limited")
        self.assertTrue(answer.citations)

    async def test_stream_emits_status_sources_delta_and_done(self) -> None:
        service = RAGService(
            retriever=InMemoryHybridRetriever([chunk("c1", "密码至少十二位。")]),
            chat_model=DeterministicChatModel(),
        )
        events = [event async for event in service.stream(RAGRequest(query="密码要求"))]
        self.assertEqual(events[0].event, "status")
        self.assertEqual(events[1].event, "sources")
        self.assertEqual(events[-1].event, "done")
        self.assertTrue(any(event.event == "delta" for event in events))


if __name__ == "__main__":
    unittest.main()
