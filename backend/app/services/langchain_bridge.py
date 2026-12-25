from __future__ import annotations

from typing import Any, Sequence

from .rag import RAGAnswer, RAGRequest, RAGService, RetrievedChunk


class LangChainUnavailableError(RuntimeError):
    pass


def build_rag_chain(service: RAGService) -> Any:
    """Run the validated RAG service through a LangChain async runnable."""
    from langchain_core.runnables import RunnableLambda

    async def invoke(request: RAGRequest) -> RAGAnswer:
        return await service.answer(request)

    return RunnableLambda(invoke, name="knowledge_rag")


async def run_rag_chain(service: RAGService, request: RAGRequest) -> RAGAnswer:
    from langsmith import tracing_context

    # Enterprise content stays in the configured provider and local logs.
    with tracing_context(enabled=False):
        return await build_rag_chain(service).ainvoke(request)


def to_langchain_documents(chunks: Sequence[RetrievedChunk]) -> list[Any]:
    """Convert normalized chunks only when LangChain is installed."""

    try:
        from langchain_core.documents import Document
    except ImportError as exc:
        raise LangChainUnavailableError(
            "Install langchain-core to create LangChain Documents"
        ) from exc
    return [
        Document(
            page_content=chunk.content,
            metadata={
                "chunk_id": chunk.chunk_id,
                "document_id": chunk.document_id,
                "filename": chunk.filename,
                "knowledge_base_id": chunk.knowledge_base_id,
                "score": chunk.score,
                "heading_path": list(chunk.heading_path),
                **dict(chunk.metadata),
            },
        )
        for chunk in chunks
    ]


def build_langchain_runnable(service: RAGService) -> Any:
    """Expose the same validated pipeline as a LangChain Runnable.

    The business pipeline remains testable without LangChain.  Deployments that
    install ``langchain-core`` can compose this Runnable with callbacks/tracing.
    """

    try:
        from langchain_core.runnables import RunnableLambda
    except ImportError as exc:
        raise LangChainUnavailableError(
            "Install langchain-core to build the optional RAG Runnable"
        ) from exc

    async def invoke(payload: dict[str, Any]) -> dict[str, Any]:
        request = RAGRequest(
            query=str(payload["query"]),
            knowledge_base_ids=tuple(payload.get("knowledge_base_ids") or ()),
            recall_count=int(payload.get("recall_count", 20)),
            result_count=int(payload.get("result_count", 6)),
            context_token_budget=int(payload.get("context_token_budget", 4000)),
            use_rerank=bool(payload.get("use_rerank", True)),
        )
        return (await service.answer(request)).to_dict()

    return RunnableLambda(invoke)
