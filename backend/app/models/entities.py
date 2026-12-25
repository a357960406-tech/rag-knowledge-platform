from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.enums import (
    DocumentStatus,
    KnowledgeBaseStatus,
    MessageRole,
    ModelCapability,
    ModelProvider,
    ModelStatus,
    RequestStatus,
    Role,
    TaskStatus,
    TaskType,
)
from app.db.base import Base, TimestampMixin, UUIDPrimaryKeyMixin, utc_now


def enum_column(enum_type: type, *, default: object | None = None) -> Mapped[Any]:
    return mapped_column(
        Enum(enum_type, native_enum=False, values_callable=lambda values: [item.value for item in values]),
        default=default,
        nullable=False,
    )


class KnowledgeBase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "knowledge_bases"

    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    status: Mapped[KnowledgeBaseStatus] = enum_column(
        KnowledgeBaseStatus, default=KnowledgeBaseStatus.ACTIVE
    )
    embedding_model_config_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    parse_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    retrieval_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    active_index_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    embedding_model_config: Mapped[ModelConfig | None] = relationship(
        back_populates="knowledge_bases"
    )
    documents: Mapped[list[Document]] = relationship(
        back_populates="knowledge_base", cascade="all, delete-orphan", passive_deletes=True
    )
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="knowledge_base", cascade="all, delete-orphan", passive_deletes=True
    )
    tasks: Mapped[list[TaskRecord]] = relationship(
        back_populates="knowledge_base", passive_deletes=True
    )


class Document(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("knowledge_base_id", "sha256", name="uq_document_kb_sha256"),
        Index("ix_documents_kb_status", "knowledge_base_id", "status"),
    )

    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    extension: Mapped[str] = mapped_column(String(20), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[DocumentStatus] = enum_column(
        DocumentStatus, default=DocumentStatus.UPLOADED
    )
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    chunk_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    source_metadata: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    knowledge_base: Mapped[KnowledgeBase] = relationship(back_populates="documents")
    chunks: Mapped[list[Chunk]] = relationship(
        back_populates="document", cascade="all, delete-orphan", passive_deletes=True
    )
    tasks: Mapped[list[TaskRecord]] = relationship(
        back_populates="document", passive_deletes=True
    )


class Chunk(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "chunks"
    __table_args__ = (
        UniqueConstraint("document_id", "ordinal", name="uq_chunk_document_ordinal"),
        Index("ix_chunks_kb_document", "knowledge_base_id", "document_id"),
    )

    knowledge_base_id: Mapped[str] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="CASCADE"), nullable=False, index=True
    )
    document_id: Mapped[str] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(30), default="text", nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    token_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    title_path: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    locator: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    content_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    parser_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    chunker_version: Mapped[str | None] = mapped_column(String(60), nullable=True)
    embedding: Mapped[list[float] | None] = mapped_column(JSON, nullable=True)
    embedding_signature: Mapped[str | None] = mapped_column(String(64), nullable=True)
    embedding_content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    knowledge_base: Mapped[KnowledgeBase] = relationship(back_populates="chunks")
    document: Mapped[Document] = relationship(back_populates="chunks")


class ModelConfig(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "model_configs"
    __table_args__ = (
        UniqueConstraint("display_name", name="uq_model_config_display_name"),
        Index("ix_model_configs_capability_status", "capability", "status"),
    )

    display_name: Mapped[str] = mapped_column(String(120), nullable=False)
    provider: Mapped[ModelProvider] = enum_column(ModelProvider)
    capability: Mapped[ModelCapability] = enum_column(ModelCapability)
    model_name: Mapped[str] = mapped_column(String(200), nullable=False)
    base_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    encrypted_api_key: Mapped[str | None] = mapped_column(Text, nullable=True)
    api_key_last_four: Mapped[str | None] = mapped_column(String(4), nullable=True)
    status: Mapped[ModelStatus] = enum_column(ModelStatus, default=ModelStatus.UNTESTED)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    dimensions: Mapped[int | None] = mapped_column(Integer, nullable=True)
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    knowledge_bases: Mapped[list[KnowledgeBase]] = relationship(
        back_populates="embedding_model_config"
    )


class ConversationAgent(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversation_agents"

    name: Mapped[str] = mapped_column(String(120), unique=True, index=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, default="", nullable=False)
    system_prompt: Mapped[str] = mapped_column(Text, default="", nullable=False)
    application_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    application_settings: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    knowledge_base_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    llm_model_config_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL"), nullable=True
    )
    rerank_model_config_id: Mapped[str | None] = mapped_column(
        ForeignKey("model_configs.id", ondelete="SET NULL"), nullable=True
    )
    recall_count: Mapped[int] = mapped_column(Integer, default=20, nullable=False)
    result_count: Mapped[int] = mapped_column(Integer, default=6, nullable=False)
    use_rerank: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    conversations: Mapped[list[Conversation]] = relationship(back_populates="agent")
    index_snapshot: Mapped[AgentIndex | None] = relationship(cascade="all, delete-orphan", passive_deletes=True, uselist=False)

    @property
    def chunk_config(self) -> dict[str, Any] | None:
        return self.index_snapshot.config if self.index_snapshot else None


class ApplicationVersion(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "application_versions"
    __table_args__ = (UniqueConstraint('agent_id', 'version_number', name='uq_application_version'),)
    agent_id: Mapped[str] = mapped_column(ForeignKey('conversation_agents.id', ondelete='CASCADE'), index=True, nullable=False)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    note: Mapped[str] = mapped_column(Text, default='', nullable=False)


class WorkflowDefinition(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = 'workflow_definitions'
    agent_id: Mapped[str] = mapped_column(ForeignKey('conversation_agents.id', ondelete='CASCADE'), unique=True, index=True, nullable=False)
    graph: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)


class WorkflowExecution(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = 'workflow_executions'
    agent_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)
    anonymous_session_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    output: Mapped[str | None] = mapped_column(Text, nullable=True)
    events: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class AgentIndex(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "agent_indexes"

    agent_id: Mapped[str] = mapped_column(ForeignKey("conversation_agents.id", ondelete="CASCADE"), unique=True, nullable=False, index=True)
    config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    fingerprint: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    chunks: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)


class Conversation(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "conversations"
    __table_args__ = (Index("ix_conversations_session_updated", "anonymous_session_id", "updated_at"),)

    anonymous_session_id: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), default="新会话", nullable=False)
    selected_knowledge_base_ids: Mapped[list[str]] = mapped_column(
        JSON, default=list, nullable=False
    )
    agent_id: Mapped[str | None] = mapped_column(
        ForeignKey("conversation_agents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    published_version: Mapped[int | None] = mapped_column(Integer, nullable=True)

    agent: Mapped[ConversationAgent | None] = relationship(back_populates="conversations")

    messages: Mapped[list[Message]] = relationship(
        back_populates="conversation",
        cascade="all, delete-orphan",
        passive_deletes=True,
        order_by="Message.created_at",
    )
    request_logs: Mapped[list[RequestLog]] = relationship(
        back_populates="conversation", passive_deletes=True
    )


class Message(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "messages"
    __table_args__ = (Index("ix_messages_conversation_created", "conversation_id", "created_at"),)

    conversation_id: Mapped[str] = mapped_column(
        ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[MessageRole] = enum_column(MessageRole)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    citations: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class RequestLog(UUIDPrimaryKeyMixin, Base):
    __tablename__ = "request_logs"
    __table_args__ = (
        Index("ix_request_logs_created_status", "created_at", "status"),
        Index("ix_request_logs_trace_id", "trace_id"),
    )

    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    conversation_id: Mapped[str | None] = mapped_column(
        ForeignKey("conversations.id", ondelete="SET NULL"), nullable=True, index=True
    )
    anonymous_session_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    display_role: Mapped[Role] = enum_column(Role, default=Role.USER)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    knowledge_base_ids: Mapped[list[str]] = mapped_column(JSON, default=list, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(50), nullable=True)
    model_name: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[RequestStatus] = enum_column(RequestStatus, default=RequestStatus.SUCCESS)
    prompt_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completion_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_tokens: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    token_estimated: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    queue_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    embedding_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    retrieval_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    rerank_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    first_token_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    generation_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    total_ms: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    citation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_code: Mapped[str | None] = mapped_column(String(100), nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, nullable=False
    )

    conversation: Mapped[Conversation | None] = relationship(back_populates="request_logs")


class EvaluationCase(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evaluation_cases"
    log_id: Mapped[str] = mapped_column(String(36), unique=True, nullable=False)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False)
    query: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str] = mapped_column(Text, default="", nullable=False)
    expected: Mapped[str] = mapped_column(Text, default="", nullable=False)


class EvaluationRun(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "evaluation_runs"
    agent_id: Mapped[str] = mapped_column(String(36), nullable=False)
    agent_name: Mapped[str] = mapped_column(String(120), nullable=False)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="running")
    results: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)


class TaskRecord(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "task_records"
    __table_args__ = (Index("ix_task_records_status_updated", "status", "updated_at"),)

    task_type: Mapped[TaskType] = enum_column(TaskType)
    status: Mapped[TaskStatus] = enum_column(TaskStatus, default=TaskStatus.PENDING)
    knowledge_base_id: Mapped[str | None] = mapped_column(
        ForeignKey("knowledge_bases.id", ondelete="SET NULL"), nullable=True, index=True
    )
    document_id: Mapped[str | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True
    )
    stage: Mapped[str | None] = mapped_column(String(80), nullable=True)
    progress: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    max_attempts: Mapped[int] = mapped_column(Integer, default=3, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    knowledge_base: Mapped[KnowledgeBase | None] = relationship(back_populates="tasks")
    document: Mapped[Document | None] = relationship(back_populates="tasks")

