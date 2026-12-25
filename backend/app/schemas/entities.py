from __future__ import annotations

from datetime import datetime
import re
from typing import Any, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator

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


T = TypeVar("T")


def _validate_parse_config(value: dict[str, Any] | None) -> dict[str, Any] | None:
    if value is None:
        return value
    strategy = str(value.get("strategy") or "smart")
    if strategy not in {"smart", "length", "page", "heading", "regex", "separator", "table_rows", "parent_child"}:
        raise ValueError("不支持的切块方式")
    max_chars = int(value.get("max_chars", 1200))
    overlap_chars = int(value.get("overlap_chars", 120))
    if not 100 <= max_chars <= 6000:
        raise ValueError("分段最大长度必须在 100 到 6000 之间")
    if not 0 <= overlap_chars < max_chars:
        raise ValueError("重叠长度必须小于分段最大长度")
    if strategy == "parent_child" and value.get("child_max_chars") is not None:
        child_max = int(value["child_max_chars"])
        if not 100 <= child_max <= max_chars:
            raise ValueError("子块长度须在 100 和父块长度之间")
        if not 0 <= int(value.get("child_overlap_chars", 0)) < child_max:
            raise ValueError("子块重叠长度须小于子块长度")
    if strategy == "regex":
        pattern = str(value.get("regex_pattern") or "")
        if not pattern or len(pattern) > 200:
            raise ValueError("正则表达式不能为空且不能超过 200 个字符")
        try:
            re.compile(pattern)
        except re.error as exc:
            raise ValueError("正则表达式格式错误") from exc
    if strategy == "separator" and not value.get("separators"):
        raise ValueError("按符号切分时至少选择一个标识符")
    return value


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class KnowledgeBaseCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    embedding_model_config_id: str | None = None
    parse_config: dict[str, Any] = Field(default_factory=dict)
    retrieval_config: dict[str, Any] = Field(default_factory=dict)

    _parse_config_validator = field_validator("parse_config")(_validate_parse_config)


class KnowledgeBaseUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    status: KnowledgeBaseStatus | None = None
    embedding_model_config_id: str | None = None
    parse_config: dict[str, Any] | None = None
    retrieval_config: dict[str, Any] | None = None
    active_index_version: int | None = Field(default=None, ge=0)

    _parse_config_validator = field_validator("parse_config")(_validate_parse_config)


class KnowledgeBaseOut(ORMModel):
    id: str
    name: str
    description: str
    status: KnowledgeBaseStatus
    embedding_model_config_id: str | None
    parse_config: dict[str, Any]
    retrieval_config: dict[str, Any]
    active_index_version: int
    document_count: int = 0
    chunk_count: int = 0
    failed_document_count: int = 0
    created_at: datetime
    updated_at: datetime


class DocumentCreate(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    extension: str = Field(min_length=1, max_length=20)
    mime_type: str = Field(min_length=1, max_length=120)
    size_bytes: int = Field(default=0, ge=0)
    sha256: str = Field(pattern=r"^[0-9a-fA-F]{64}$")
    storage_key: str | None = Field(default=None, max_length=500)
    source_metadata: dict[str, Any] = Field(default_factory=dict)


class DocumentUpdate(BaseModel):
    filename: str | None = Field(default=None, min_length=1, max_length=255)
    status: DocumentStatus | None = None
    progress: int | None = Field(default=None, ge=0, le=100)
    chunk_count: int | None = Field(default=None, ge=0)
    error_message: str | None = None
    source_metadata: dict[str, Any] | None = None


class DocumentChunkConfigUpdate(BaseModel):
    chunk_config: dict[str, Any]

    _chunk_config_validator = field_validator("chunk_config")(_validate_parse_config)


class DocumentMetadataUpdate(BaseModel):
    time: list[str] = Field(default_factory=list, max_length=6)
    version: str = Field(default="", max_length=80)
    subjects: list[str] = Field(default_factory=list, max_length=8)
    owners: list[str] = Field(default_factory=list, max_length=8)
    keywords: list[str] = Field(default_factory=list, max_length=15)
    possible_questions: list[str] = Field(default_factory=list, max_length=8)
    summary: str = Field(default="", max_length=500)

    @field_validator("time", "subjects", "owners", "keywords", "possible_questions")
    @classmethod
    def clean_metadata_items(cls, values: list[str]) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for raw in values:
            value = " ".join(str(raw).split()).strip("，,。；;：: ")
            if not value or value.casefold() in seen:
                continue
            seen.add(value.casefold())
            result.append(value[:120])
        return result


class DocumentOut(ORMModel):
    id: str
    knowledge_base_id: str
    filename: str
    extension: str
    mime_type: str
    size_bytes: int
    storage_key: str
    sha256: str
    status: DocumentStatus
    progress: int
    chunk_count: int
    error_message: str | None
    source_metadata: dict[str, Any]
    created_at: datetime
    updated_at: datetime


class ChunkCreate(BaseModel):
    ordinal: int | None = Field(default=None, ge=0)
    content_type: str = Field(default="text", max_length=30)
    content: str = Field(min_length=1)
    token_count: int = Field(default=0, ge=0)
    title_path: list[str] = Field(default_factory=list)
    locator: dict[str, Any] = Field(default_factory=dict)
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-fA-F]{64}$")
    parser_version: str | None = Field(default=None, max_length=60)
    chunker_version: str | None = Field(default=None, max_length=60)


class ChunkUpdate(BaseModel):
    content_type: str | None = Field(default=None, max_length=30)
    content: str | None = Field(default=None, min_length=1)
    token_count: int | None = Field(default=None, ge=0)
    title_path: list[str] | None = None
    locator: dict[str, Any] | None = None


class ChunkOut(ORMModel):
    id: str
    knowledge_base_id: str
    document_id: str
    ordinal: int
    content_type: str
    content: str
    token_count: int
    title_path: list[str]
    locator: dict[str, Any]
    content_hash: str
    parser_version: str | None
    chunker_version: str | None
    created_at: datetime
    updated_at: datetime


class ModelConfigCreate(BaseModel):
    display_name: str = Field(min_length=1, max_length=120)
    provider: ModelProvider
    capability: ModelCapability
    model_name: str = Field(min_length=1, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: SecretStr | None = None
    is_default: bool = False
    dimensions: int | None = Field(default=None, gt=0)
    settings: dict[str, Any] = Field(default_factory=dict)


class ModelConfigUpdate(BaseModel):
    display_name: str | None = Field(default=None, min_length=1, max_length=120)
    model_name: str | None = Field(default=None, min_length=1, max_length=200)
    base_url: str | None = Field(default=None, max_length=500)
    api_key: SecretStr | None = None
    status: ModelStatus | None = None
    is_default: bool | None = None
    dimensions: int | None = Field(default=None, gt=0)
    settings: dict[str, Any] | None = None
    last_error: str | None = None


class ModelConfigOut(ORMModel):
    id: str
    display_name: str
    provider: ModelProvider
    capability: ModelCapability
    model_name: str
    base_url: str | None
    api_key_last_four: str | None
    status: ModelStatus
    is_default: bool
    dimensions: int | None
    settings: dict[str, Any]
    last_tested_at: datetime | None
    last_error: str | None
    created_at: datetime
    updated_at: datetime


class ConversationCreate(BaseModel):
    anonymous_session_id: str = Field(min_length=1, max_length=120)
    title: str = Field(default="新会话", min_length=1, max_length=200)
    selected_knowledge_base_ids: list[str] = Field(default_factory=list)
    agent_id: str | None = None
    published_version: int | None = Field(default=None, ge=1)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    selected_knowledge_base_ids: list[str] | None = None


class ConversationOut(ORMModel):
    id: str
    anonymous_session_id: str
    title: str
    selected_knowledge_base_ids: list[str]
    agent_id: str | None
    published_version: int | None
    created_at: datetime
    updated_at: datetime


class ConversationAgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str = Field(default="", max_length=5000)
    system_prompt: str = Field(default="", max_length=12000)
    application_type: Literal["knowledge_qa", "customer_service", "report_writer", "copywriter"] = "knowledge_qa"
    application_settings: dict[str, Any] = Field(default_factory=dict)
    knowledge_base_ids: list[str] = Field(default_factory=list)
    llm_model_config_id: str | None = None
    rerank_model_config_id: str | None = None
    recall_count: int = Field(default=20, ge=1, le=100)
    result_count: int = Field(default=6, ge=1, le=20)
    use_rerank: bool = True
    enabled: bool = True
    chunk_config: dict[str, Any] | None = None

    _chunk_config_validator = field_validator("chunk_config")(_validate_parse_config)


class ConversationAgentUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=5000)
    system_prompt: str | None = Field(default=None, max_length=12000)
    application_type: Literal["knowledge_qa", "customer_service", "report_writer", "copywriter"] | None = None
    application_settings: dict[str, Any] | None = None
    knowledge_base_ids: list[str] | None = None
    llm_model_config_id: str | None = None
    rerank_model_config_id: str | None = None
    recall_count: int | None = Field(default=None, ge=1, le=100)
    result_count: int | None = Field(default=None, ge=1, le=20)
    use_rerank: bool | None = None
    enabled: bool | None = None
    chunk_config: dict[str, Any] | None = None

    _chunk_config_validator = field_validator("chunk_config")(_validate_parse_config)


class ConversationAgentOut(ORMModel):
    id: str
    name: str
    description: str
    system_prompt: str
    application_type: str | None
    application_settings: dict[str, Any] | None
    published_version: int | None
    knowledge_base_ids: list[str]
    llm_model_config_id: str | None
    rerank_model_config_id: str | None
    recall_count: int
    result_count: int
    use_rerank: bool
    enabled: bool
    created_at: datetime
    updated_at: datetime
    chunk_config: dict[str, Any] | None = None


class MessageCreate(BaseModel):
    role: MessageRole
    content: str = Field(min_length=1)
    citations: list[dict[str, Any]] = Field(default_factory=list)
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    duration_ms: int | None = Field(default=None, ge=0)


class MessageOut(ORMModel):
    id: str
    conversation_id: str
    role: MessageRole
    content: str
    citations: list[dict[str, Any]]
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    duration_ms: int | None
    created_at: datetime
    updated_at: datetime


class RequestLogCreate(BaseModel):
    trace_id: str = Field(min_length=1, max_length=64)
    conversation_id: str | None = None
    anonymous_session_id: str | None = Field(default=None, max_length=120)
    display_role: Role = Role.USER
    query: str = Field(min_length=1)
    answer: str | None = None
    knowledge_base_ids: list[str] = Field(default_factory=list)
    provider: str | None = Field(default=None, max_length=50)
    model_name: str | None = Field(default=None, max_length=200)
    status: RequestStatus = RequestStatus.SUCCESS
    prompt_tokens: int = Field(default=0, ge=0)
    completion_tokens: int = Field(default=0, ge=0)
    total_tokens: int = Field(default=0, ge=0)
    token_estimated: bool = False
    queue_ms: int = Field(default=0, ge=0)
    embedding_ms: int = Field(default=0, ge=0)
    retrieval_ms: int = Field(default=0, ge=0)
    rerank_ms: int = Field(default=0, ge=0)
    first_token_ms: int | None = Field(default=None, ge=0)
    generation_ms: int = Field(default=0, ge=0)
    total_ms: int = Field(default=0, ge=0)
    citation_count: int = Field(default=0, ge=0)
    error_code: str | None = Field(default=None, max_length=100)
    error_message: str | None = None
    details: dict[str, Any] = Field(default_factory=dict)


class RequestLogOut(ORMModel):
    id: str
    trace_id: str
    conversation_id: str | None
    anonymous_session_id: str | None
    display_role: Role
    query: str
    answer: str | None
    knowledge_base_ids: list[str]
    provider: str | None
    model_name: str | None
    status: RequestStatus
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    token_estimated: bool
    queue_ms: int
    embedding_ms: int
    retrieval_ms: int
    rerank_ms: int
    first_token_ms: int | None
    generation_ms: int
    total_ms: int
    citation_count: int
    error_code: str | None
    error_message: str | None
    details: dict[str, Any]
    created_at: datetime


class TaskRecordCreate(BaseModel):
    task_type: TaskType
    status: TaskStatus = TaskStatus.PENDING
    knowledge_base_id: str | None = None
    document_id: str | None = None
    stage: str | None = Field(default=None, max_length=80)
    progress: int = Field(default=0, ge=0, le=100)
    attempts: int = Field(default=0, ge=0)
    max_attempts: int = Field(default=3, ge=1)
    payload: dict[str, Any] = Field(default_factory=dict)


class TaskRecordUpdate(BaseModel):
    status: TaskStatus | None = None
    stage: str | None = Field(default=None, max_length=80)
    progress: int | None = Field(default=None, ge=0, le=100)
    attempts: int | None = Field(default=None, ge=0)
    error_message: str | None = None
    payload: dict[str, Any] | None = None
    started_at: datetime | None = None
    finished_at: datetime | None = None

    @field_validator("finished_at")
    @classmethod
    def finished_after_start(cls, value: datetime | None) -> datetime | None:
        return value


class TaskRecordOut(ORMModel):
    id: str
    task_type: TaskType
    status: TaskStatus
    knowledge_base_id: str | None
    document_id: str | None
    stage: str | None
    progress: int
    attempts: int
    max_attempts: int
    error_message: str | None
    payload: dict[str, Any]
    started_at: datetime | None
    finished_at: datetime | None
    created_at: datetime
    updated_at: datetime

