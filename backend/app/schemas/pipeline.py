from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class CamelModel(BaseModel):
    model_config = ConfigDict(populate_by_name=True)


class RetrievalSearchInput(CamelModel):
    query: str = Field(min_length=1, max_length=4000)
    recall_count: int | None = Field(default=None, ge=1, le=100, alias="recallCount")
    result_count: int | None = Field(default=None, ge=1, le=20, alias="resultCount")
    rerank: bool | None = None


class CitationOut(CamelModel):
    id: int
    file: str
    knowledge_base: str = Field(alias="knowledgeBase")
    score: float
    excerpt: str
    type: str
    chunk_id: str = Field(alias="chunkId")
    document_id: str = Field(alias="documentId")


class RetrievalSearchOut(CamelModel):
    items: list[CitationOut]
    recalled: int
    retrieval_ms: int = Field(alias="retrievalMs")
    keyword_ms: int = Field(alias="keywordMs")
    rerank_ms: int = Field(alias="rerankMs")
    total_ms: int = Field(alias="totalMs")


class ChatInput(CamelModel):
    agent_id: str | None = Field(default=None, alias="agentId")
    use_published: bool = Field(default=False, alias="usePublished")
    conversation_id: str | None = Field(default=None, alias="conversationId")
    query: str = Field(min_length=1, max_length=8000)
    knowledge_base_ids: list[str] = Field(default_factory=list, alias="knowledgeBaseIds")


class ChatMessageOut(BaseModel):
    id: str
    role: str
    content: str
    citations: list[CitationOut]
    meta: str


class ChatOut(CamelModel):
    conversation_id: str = Field(alias="conversationId")
    message: ChatMessageOut

