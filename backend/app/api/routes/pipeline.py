from __future__ import annotations

import time
from dataclasses import replace
from types import SimpleNamespace
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy import select

from app.api.dependencies import AppSettings, CurrentRole, DBSession, get_or_404
from app.core.enums import MessageRole, ModelCapability, RequestStatus
from app.db.base import utc_now
from app.models import ApplicationVersion, Chunk, Conversation, ConversationAgent, Document, KnowledgeBase, Message, ModelConfig, RequestLog
from app.providers.base import ChatMessage, ProviderError, RerankCandidate
from app.schemas.pipeline import (
    ChatInput,
    ChatMessageOut,
    ChatOut,
    CitationOut,
    RetrievalSearchInput,
    RetrievalSearchOut,
)
from app.services.model_runtime import ModelConfigurationError, default_model_config, model_factory, model_spec
from app.services.rag import RAGRequest, RAGService, RetrievedChunk
from app.services.langchain_bridge import run_rag_chain
from app.services.vector_index import KnowledgeRetriever


router = APIRouter(tags=["rag-pipeline"])


def _chunks(db: DBSession, knowledge_base_ids: list[str]) -> list[RetrievedChunk]:
    statement = (
        select(Chunk, Document, KnowledgeBase)
        .join(Document, Chunk.document_id == Document.id)
        .join(KnowledgeBase, Chunk.knowledge_base_id == KnowledgeBase.id)
        .where(Document.status == "ready")
    )
    if knowledge_base_ids:
        statement = statement.where(Chunk.knowledge_base_id.in_(knowledge_base_ids))
    rows = db.execute(statement.order_by(Chunk.document_id, Chunk.ordinal)).all()
    return [
        RetrievedChunk(
            chunk_id=chunk.id,
            document_id=document.id,
            filename=document.filename,
            content=chunk.content,
            score=0.0,
            knowledge_base_id=knowledge_base.id,
            heading_path=tuple(chunk.title_path),
            metadata={
                "token_count": chunk.token_count,
                "knowledge_base_id": knowledge_base.id,
                "knowledge_base_name": knowledge_base.name,
                "content_type": chunk.content_type,
                "extension": document.extension,
                **({"parent_id": chunk.locator["parent_id"], "parent_content": chunk.locator["parent_content"]} if chunk.locator.get("parent_id") and chunk.locator.get("parent_content") else {}),
            },
        )
        for chunk, document, knowledge_base in rows
    ]


def _citation(item: RetrievedChunk, index: int) -> CitationOut:
    return CitationOut(
        id=index,
        file=item.filename,
        knowledgeBase=str(item.metadata.get("knowledge_base_name") or "企业知识库"),
        score=max(0.0, min(1.0, float(item.score))),
        excerpt=item.content[:500],
        type=str(item.metadata.get("extension") or item.metadata.get("content_type") or "文件")
        .lstrip(".")
        .upper(),
        chunkId=item.chunk_id,
        documentId=item.document_id,
    )


@router.post(
    "/knowledge-bases/{knowledge_base_id}/search",
    response_model=RetrievalSearchOut,
    response_model_by_alias=True,
)
async def search_knowledge_base(
    knowledge_base_id: str,
    payload: RetrievalSearchInput,
    db: DBSession,
    settings: AppSettings,
) -> RetrievalSearchOut:
    knowledge_base = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    retrieval_config = dict(knowledge_base.retrieval_config or {})
    recall_count = payload.recall_count or int(retrieval_config.get("recall_count", 20))
    result_count = payload.result_count or int(retrieval_config.get("result_count", 6))
    use_rerank = payload.rerank if payload.rerank is not None else bool(
        retrieval_config.get("use_rerank", True)
    )
    started = time.perf_counter()
    retriever = KnowledgeRetriever(db, settings, _chunks(db, [knowledge_base_id]))
    retrieval_started = time.perf_counter()
    recalled = list(
        await retriever.retrieve(
            payload.query,
            knowledge_base_ids=[knowledge_base_id],
            top_k=recall_count,
        )
    )
    retrieval_ms = int((time.perf_counter() - retrieval_started) * 1000)
    rerank_ms = 0
    recalled_count = len(recalled)
    if use_rerank and recalled:
        rerank_started = time.perf_counter()
        config = default_model_config(db, ModelCapability.RERANK)
        reranker = model_factory(settings).create_rerank(
            model_spec(config, ModelCapability.RERANK, settings)
        )
        result = await reranker.rerank(
            payload.query,
            [RerankCandidate(item.chunk_id, item.content, item.metadata) for item in recalled],
            top_n=result_count,
        )
        by_id = {item.chunk_id: item for item in recalled}
        recalled = [
            replace(by_id[item.chunk_id], score=item.score, rerank_score=item.score)
            for item in result.items
            if item.chunk_id in by_id
        ]
        rerank_ms = int((time.perf_counter() - rerank_started) * 1000)
    selected = recalled[:result_count]
    db.commit()
    total_ms = int((time.perf_counter() - started) * 1000)
    return RetrievalSearchOut(
        items=[_citation(item, index) for index, item in enumerate(selected, start=1)],
        recalled=recalled_count,
        retrievalMs=retrieval_ms,
        keywordMs=retrieval_ms,
        rerankMs=rerank_ms,
        totalMs=total_ms,
    )


@router.post("/chat", response_model=ChatOut, response_model_by_alias=True)
async def chat(
    payload: ChatInput,
    request: Request,
    db: DBSession,
    settings: AppSettings,
    role: CurrentRole,
) -> ChatOut:
    request_started = time.perf_counter()
    agent = get_or_404(db, ConversationAgent, payload.agent_id, "对话 Agent") if payload.agent_id else None
    if agent is not None and not agent.enabled:
        raise HTTPException(status_code=409, detail={"code": "AGENT_DISABLED", "message": "该对话 Agent 已停用。"})
    published_version = agent.published_version if agent and payload.use_published else None
    if payload.use_published:
        if not agent or not agent.published_version:
            raise HTTPException(status_code=409, detail={"code": "NOT_PUBLISHED", "message": "该应用尚未发布。"})
        version = db.scalar(select(ApplicationVersion).where(ApplicationVersion.agent_id == agent.id, ApplicationVersion.version_number == agent.published_version))
        if not version:
            raise HTTPException(status_code=409, detail={"code": "VERSION_MISSING", "message": "发布版本不存在，请重新发布。"})
        if version.config.get('workflow'):
            raise HTTPException(status_code=409, detail={"code": "WORKFLOW_REQUIRED", "message": "该应用需要通过工作流执行入口运行。"})
        agent = SimpleNamespace(id=agent.id, enabled=agent.enabled, **version.config)
    knowledge_base_ids = list(
        dict.fromkeys(agent.knowledge_base_ids if agent is not None else payload.knowledge_base_ids)
    )
    if knowledge_base_ids:
        found = set(
            db.scalars(
                select(KnowledgeBase.id).where(KnowledgeBase.id.in_(knowledge_base_ids))
            ).all()
        )
        if found != set(knowledge_base_ids):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "INVALID_KNOWLEDGE_BASES", "message": "包含不存在的知识库。"},
            )

    conversation = db.get(Conversation, payload.conversation_id) if payload.conversation_id else None
    if conversation is None:
        conversation = Conversation(
            id=payload.conversation_id or str(uuid4()),
            anonymous_session_id="browser-session",
            title=payload.query[:40],
            selected_knowledge_base_ids=knowledge_base_ids,
            agent_id=agent.id if agent else None,
            published_version=published_version,
        )
        db.add(conversation)
        db.flush()
    else:
        if agent and conversation.agent_id and conversation.agent_id != agent.id:
            raise HTTPException(status_code=409, detail={"code": "CONVERSATION_AGENT_MISMATCH", "message": "会话属于其他应用，请新建会话。"})
        if conversation.published_version != published_version:
            raise HTTPException(status_code=409, detail={"code": "CONVERSATION_VERSION_MISMATCH", "message": "应用版本已变化，请新建会话。"})
        conversation.selected_knowledge_base_ids = knowledge_base_ids
        if agent:
            conversation.agent_id = agent.id

    user_message = Message(
        conversation_id=conversation.id,
        role=MessageRole.USER,
        content=payload.query,
    )
    db.add(user_message)
    db.flush()

    prior = db.scalars(
        select(Message)
        .where(Message.conversation_id == conversation.id, Message.id != user_message.id)
        .order_by(Message.created_at.desc())
        .limit(6)
    ).all()
    history = tuple(
        ChatMessage(item.role.value, item.content)
        for item in reversed(prior)
        if item.role in {MessageRole.USER, MessageRole.ASSISTANT}
    )
    try:
        llm_config = db.get(ModelConfig, agent.llm_model_config_id) if agent and agent.llm_model_config_id else default_model_config(db, ModelCapability.LLM)
        rerank_config = db.get(ModelConfig, agent.rerank_model_config_id) if agent and agent.rerank_model_config_id else default_model_config(db, ModelCapability.RERANK)
        factory = model_factory(settings)
        selected_chunks = _chunks(db, knowledge_base_ids) if knowledge_base_ids else []
        kb_retrieval_config: dict = {}
        if not agent and knowledge_base_ids:
            first_kb = db.get(KnowledgeBase, knowledge_base_ids[0])
            kb_retrieval_config = dict(first_kb.retrieval_config or {}) if first_kb else {}
        use_rerank = agent.use_rerank if agent else bool(kb_retrieval_config.get("use_rerank", True))
        service = RAGService(
            retriever=KnowledgeRetriever(db, settings, selected_chunks),
            chat_model=factory.create_chat(model_spec(llm_config, ModelCapability.LLM, settings)),
            rerank_model=factory.create_rerank(model_spec(rerank_config, ModelCapability.RERANK, settings)) if use_rerank else None,
        )
        answer = await run_rag_chain(service,
            RAGRequest(
                query=payload.query,
                knowledge_base_ids=tuple(knowledge_base_ids),
                history=history,
                recall_count=agent.recall_count if agent else int(kb_retrieval_config.get("recall_count", 20)),
                result_count=agent.result_count if agent else int(kb_retrieval_config.get("result_count", 6)),
                context_token_budget=int(kb_retrieval_config.get("context_token_budget", 4000)),
                min_relevance_score=float(kb_retrieval_config.get("min_relevance_score", 0.0)),
                use_rerank=use_rerank,
                system_prompt=agent.system_prompt if agent else "",
            )
        )
    except (ModelConfigurationError, ProviderError, ValueError) as exc:
        db.rollback()
        db.add(RequestLog(
            trace_id=getattr(request.state, "trace_id", uuid4().hex),
            display_role=role, query=payload.query, knowledge_base_ids=knowledge_base_ids,
            status=RequestStatus.FAILED, error_code=type(exc).__name__,
            error_message=str(exc)[:2000], total_ms=round((time.perf_counter() - request_started) * 1000),
            details={"agent_id": payload.agent_id, "stage": "rag", "published_version": published_version, "execution_source": getattr(request.state, 'execution_source', 'chat')},
        ))
        db.commit()
        if isinstance(exc, ModelConfigurationError):
            raise
        raise HTTPException(status_code=502, detail={"code": "RAG_EXECUTION_FAILED", "message": str(exc)}) from exc
    knowledge_names = {
        item.id: item.name
        for item in db.scalars(
            select(KnowledgeBase).where(KnowledgeBase.id.in_(knowledge_base_ids))
        ).all()
    }
    citation_items = [
        CitationOut(
            id=index,
            file=item.filename,
            knowledgeBase=knowledge_names.get(
                str(item.metadata.get("knowledge_base_id") or ""),
                str(item.metadata.get("knowledge_base_name") or "企业知识库"),
            ),
            score=max(0.0, min(1.0, item.score)),
            excerpt=item.snippet,
            type=str(item.metadata.get("extension") or "文件").lstrip(".").upper(),
            chunkId=item.chunk_id,
            documentId=item.document_id,
        )
        for index, item in enumerate(answer.citations, start=1)
    ]
    citation_payload = [item.model_dump(by_alias=True) for item in citation_items]
    assistant = Message(
        conversation_id=conversation.id,
        role=MessageRole.ASSISTANT,
        content=answer.answer,
        citations=citation_payload,
        prompt_tokens=answer.usage.prompt_tokens,
        completion_tokens=answer.usage.completion_tokens,
        total_tokens=answer.usage.total_tokens,
        duration_ms=round(answer.timings.total_ms),
    )
    db.add(assistant)
    conversation.updated_at = utc_now()
    db.flush()
    db.add(
        RequestLog(
            trace_id=getattr(request.state, "trace_id", answer.trace_id),
            conversation_id=conversation.id,
            anonymous_session_id=conversation.anonymous_session_id,
            display_role=role,
            query=payload.query,
            answer=answer.answer,
            knowledge_base_ids=knowledge_base_ids,
            provider=llm_config.provider.value if llm_config else "mock",
            model_name=answer.model,
            status=RequestStatus.SUCCESS,
            prompt_tokens=answer.usage.prompt_tokens,
            completion_tokens=answer.usage.completion_tokens,
            total_tokens=answer.usage.total_tokens,
            token_estimated=answer.usage.estimated,
            retrieval_ms=round(answer.timings.retrieval_ms),
            rerank_ms=round(answer.timings.rerank_ms),
            generation_ms=round(answer.timings.generation_ms),
            first_token_ms=round(answer.timings.first_token_ms) if answer.timings.first_token_ms else None,
            total_ms=round(answer.timings.total_ms),
            citation_count=len(citation_items),
            details={"retrieved_count": answer.retrieved_count, "agent_id": agent.id if agent else None, "published_version": published_version, "execution_source": getattr(request.state, 'execution_source', 'chat'), "rerank_fallback": answer.rerank_fallback, "rerank_error": answer.metadata.get("rerank_error"), "trace": answer.metadata.get("trace")},
        )
    )
    db.commit()
    db.refresh(assistant)
    return ChatOut(
        conversationId=conversation.id,
        message=ChatMessageOut(
            id=assistant.id,
            role="assistant",
            content=assistant.content,
            citations=citation_items,
            meta=f"用时 {answer.timings.total_ms / 1000:.1f} 秒 · {answer.usage.total_tokens:,} Tokens",
        ),
    )
