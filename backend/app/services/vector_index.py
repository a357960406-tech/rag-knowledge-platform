"""Small single-server vector cache for the configured embedding model."""
import hashlib
import json
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.enums import ModelCapability
from app.models import Chunk, KnowledgeBase, ModelConfig
from app.services.model_runtime import default_model_config, model_factory, model_spec
from app.services.rag import InMemoryHybridRetriever, RetrievedChunk, Retriever


def embedding_config(db: Session, kb: KnowledgeBase) -> ModelConfig | None:
    return db.get(ModelConfig, kb.embedding_model_config_id) if kb.embedding_model_config_id else default_model_config(db, ModelCapability.EMBEDDING)


def embedding_signature(config: ModelConfig | None) -> str:
    value = {'id': config.id, 'provider': config.provider.value, 'model': config.model_name, 'base': config.base_url, 'dimensions': config.dimensions, 'settings': config.settings} if config else {'provider': 'mock', 'model': 'mock-embedding'}
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


class KnowledgeRetriever(Retriever):
    def __init__(self, db: Session, settings: Settings, chunks: Sequence[RetrievedChunk]) -> None:
        self.db, self.settings, self.chunks = db, settings, chunks

    async def retrieve(self, query: str, *, knowledge_base_ids: Sequence[str] = (), top_k: int = 20) -> tuple[RetrievedChunk, ...]:
        allowed = set(knowledge_base_ids)
        groups: dict[str, list[RetrievedChunk]] = {}
        for chunk in self.chunks:
            if chunk.knowledge_base_id and (not allowed or chunk.knowledge_base_id in allowed):
                groups.setdefault(chunk.knowledge_base_id, []).append(chunk)
        combined: list[RetrievedChunk] = []
        for kb_id, candidates in groups.items():
            kb = self.db.get(KnowledgeBase, kb_id)
            if not kb:
                continue
            config = embedding_config(self.db, kb)
            signature = embedding_signature(config)
            model = model_factory(self.settings).create_embedding(model_spec(config, ModelCapability.EMBEDDING, self.settings))
            rows = {row.id: row for row in self.db.scalars(select(Chunk).where(Chunk.id.in_([item.chunk_id for item in candidates]))).all()}
            stale = [rows[item.chunk_id] for item in candidates if item.chunk_id in rows and (not rows[item.chunk_id].embedding or rows[item.chunk_id].embedding_signature != signature or rows[item.chunk_id].embedding_content_hash != rows[item.chunk_id].content_hash)]
            for start in range(0, len(stale), 10):
                batch = stale[start:start + 10]
                result = await model.embed([row.content for row in batch], input_type='document')
                if len(result.vectors) != len(batch) or not result.dimension:
                    raise ValueError('Embedding 模型未返回有效的片段向量')
                for row, vector in zip(batch, result.vectors, strict=True):
                    row.embedding = list(vector)
                    row.embedding_signature = signature
                    row.embedding_content_hash = row.content_hash
            self.db.flush()
            available = [item for item in candidates if item.chunk_id in rows and rows[item.chunk_id].embedding]
            vectors = [rows[item.chunk_id].embedding for item in available]
            retriever = InMemoryHybridRetriever(available, embedding_model=model, vectors=vectors)
            combined.extend(await retriever.retrieve(query, knowledge_base_ids=[kb_id], top_k=top_k))
        combined.sort(key=lambda chunk: (-chunk.score, chunk.chunk_id))
        return tuple(combined[:top_k])
