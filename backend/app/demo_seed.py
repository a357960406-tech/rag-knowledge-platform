from hashlib import sha256

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.enums import (
    DocumentStatus,
    MessageRole,
    ModelCapability,
    ModelProvider,
    ModelStatus,
    RequestStatus,
    Role,
    TaskStatus,
    TaskType,
)
from app.models import (
    Chunk,
    Conversation,
    Document,
    KnowledgeBase,
    Message,
    ModelConfig,
    RequestLog,
    TaskRecord,
)


def seed_demo_data(db: Session) -> bool:
    """Insert review data once. Returns True when new data was created."""
    if db.scalar(select(KnowledgeBase.id).where(KnowledgeBase.name == "产品与解决方案")):
        return False

    llm = ModelConfig(
        display_name="通义主对话模型",
        provider=ModelProvider.TONGYI,
        capability=ModelCapability.LLM,
        model_name="qwen-plus",
        status=ModelStatus.AVAILABLE,
        is_default=True,
    )
    embedding = ModelConfig(
        display_name="知识向量模型",
        provider=ModelProvider.TONGYI,
        capability=ModelCapability.EMBEDDING,
        model_name="text-embedding-v3",
        status=ModelStatus.AVAILABLE,
        is_default=True,
        dimensions=1024,
    )
    rerank = ModelConfig(
        display_name="检索重排模型",
        provider=ModelProvider.TONGYI,
        capability=ModelCapability.RERANK,
        model_name="gte-rerank-v2",
        status=ModelStatus.AVAILABLE,
        is_default=True,
    )
    ocr = ModelConfig(
        display_name="文档 OCR",
        provider=ModelProvider.TONGYI,
        capability=ModelCapability.OCR,
        model_name="qwen-vl-ocr",
        status=ModelStatus.AVAILABLE,
        is_default=True,
    )
    db.add_all([llm, embedding, rerank, ocr])
    db.flush()

    product = KnowledgeBase(
        name="产品与解决方案",
        description="产品白皮书、功能说明、实施手册与常见问题",
        embedding_model_config_id=embedding.id,
        retrieval_config={"mode": "hybrid", "recall_count": 20, "result_count": 5, "rerank": True},
        parse_config={"strategy": "smart", "chunk_size": 800, "overlap": 120},
        active_index_version=1,
    )
    hr = KnowledgeBase(
        name="人事制度",
        description="员工手册、考勤、福利与行政制度",
        embedding_model_config_id=embedding.id,
        retrieval_config={"mode": "hybrid", "recall_count": 20, "result_count": 5, "rerank": True},
        active_index_version=1,
    )
    db.add_all([product, hr])
    db.flush()

    product_body = "系统支持单机 Docker Compose 部署，并为服务拆分和横向扩展保留清晰边界。"
    product_doc = Document(
        knowledge_base_id=product.id,
        filename="企业级知识库产品白皮书.pdf",
        extension=".pdf",
        mime_type="application/pdf",
        size_bytes=8_800_000,
        storage_key=f"documents/{product.id}/demo-product.pdf",
        sha256=sha256(product_body.encode()).hexdigest(),
        status=DocumentStatus.READY,
        progress=100,
        chunk_count=1,
        source_metadata={"parser": "demo"},
    )
    hr_body = "试用期员工可按公司制度享受基础福利，具体标准以最新员工手册为准。"
    hr_doc = Document(
        knowledge_base_id=hr.id,
        filename="员工手册.docx",
        extension=".docx",
        mime_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        size_bytes=1_250_000,
        storage_key=f"documents/{hr.id}/demo-handbook.docx",
        sha256=sha256(hr_body.encode()).hexdigest(),
        status=DocumentStatus.READY,
        progress=100,
        chunk_count=1,
        source_metadata={"parser": "demo"},
    )
    db.add_all([product_doc, hr_doc])
    db.flush()

    product_chunk = Chunk(
        knowledge_base_id=product.id,
        document_id=product_doc.id,
        ordinal=0,
        content_type="text",
        content=product_body,
        token_count=42,
        title_path=["部署与扩展"],
        locator={"block_id": "demo-product-block-1", "page": 6},
        content_hash=sha256(product_body.encode()).hexdigest(),
        parser_version="demo-1",
        chunker_version="demo-1",
    )
    hr_chunk = Chunk(
        knowledge_base_id=hr.id,
        document_id=hr_doc.id,
        ordinal=0,
        content_type="text",
        content=hr_body,
        token_count=35,
        title_path=["员工福利"],
        locator={"block_id": "demo-hr-block-1", "paragraph_index": 18},
        content_hash=sha256(hr_body.encode()).hexdigest(),
        parser_version="demo-1",
        chunker_version="demo-1",
    )
    db.add_all([product_chunk, hr_chunk])
    db.flush()

    conversation = Conversation(
        anonymous_session_id="demo-browser-session",
        title="部署扩展咨询",
        selected_knowledge_base_ids=[product.id],
    )
    db.add(conversation)
    db.flush()
    db.add_all(
        [
            Message(
                conversation_id=conversation.id,
                role=MessageRole.USER,
                content="知识库平台如何从单机部署扩展？",
            ),
            Message(
                conversation_id=conversation.id,
                role=MessageRole.ASSISTANT,
                content="可以先采用单机 Docker Compose，后续按负载逐步拆分数据库、向量库和任务 Worker。",
                citations=[
                    {
                        "chunk_id": product_chunk.id,
                        "document_id": product_doc.id,
                        "filename": product_doc.filename,
                        "excerpt": product_body,
                    }
                ],
                prompt_tokens=680,
                completion_tokens=162,
                total_tokens=842,
                duration_ms=2380,
            ),
        ]
    )
    db.add(
        RequestLog(
            trace_id="demo-trace-001",
            conversation_id=conversation.id,
            anonymous_session_id=conversation.anonymous_session_id,
            display_role=Role.USER,
            query="知识库平台如何从单机部署扩展？",
            answer="可以先采用单机 Docker Compose，后续按负载逐步拆分数据库、向量库和任务 Worker。",
            knowledge_base_ids=[product.id],
            provider="tongyi",
            model_name="qwen-plus",
            status=RequestStatus.SUCCESS,
            prompt_tokens=680,
            completion_tokens=162,
            total_tokens=842,
            embedding_ms=92,
            retrieval_ms=184,
            rerank_ms=226,
            first_token_ms=510,
            generation_ms=1_878,
            total_ms=2_380,
            citation_count=1,
        )
    )
    db.add(
        TaskRecord(
            task_type=TaskType.DOCUMENT_IMPORT,
            status=TaskStatus.SUCCEEDED,
            knowledge_base_id=product.id,
            document_id=product_doc.id,
            stage="ready",
            progress=100,
            attempts=1,
        )
    )
    db.commit()
    return True

