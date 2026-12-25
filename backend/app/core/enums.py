from enum import StrEnum


class Role(StrEnum):
    ADMIN = "admin"
    KNOWLEDGE_MANAGER = "knowledge_manager"
    USER = "user"


class KnowledgeBaseStatus(StrEnum):
    ACTIVE = "active"
    REBUILDING = "rebuilding"
    DISABLED = "disabled"


class DocumentStatus(StrEnum):
    UPLOADED = "uploaded"
    QUEUED = "queued"
    PARSING = "parsing"
    OCR_PENDING = "ocr_pending"
    CHUNKING = "chunking"
    EMBEDDING = "embedding"
    INDEXING = "indexing"
    READY = "ready"
    FAILED = "failed"


class ModelProvider(StrEnum):
    OPENROUTER = "openrouter"
    AIHUBMIX = "aihubmix"
    TONGYI = "tongyi"


class ModelCapability(StrEnum):
    LLM = "llm"
    EMBEDDING = "embedding"
    RERANK = "rerank"
    OCR = "ocr"


class ModelStatus(StrEnum):
    UNTESTED = "untested"
    AVAILABLE = "available"
    ERROR = "error"
    DISABLED = "disabled"


class MessageRole(StrEnum):
    USER = "user"
    ASSISTANT = "assistant"
    SYSTEM = "system"


class RequestStatus(StrEnum):
    SUCCESS = "success"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskType(StrEnum):
    DOCUMENT_IMPORT = "document_import"
    DOCUMENT_REPROCESS = "document_reprocess"
    INDEX_REBUILD = "index_rebuild"
    MODEL_TEST = "model_test"


class TaskStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"

