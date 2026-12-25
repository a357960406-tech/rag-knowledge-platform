from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DBSession, ManagerRole, get_or_404
from app.core.enums import DocumentStatus, KnowledgeBaseStatus, ModelCapability
from app.models import Chunk, Document, KnowledgeBase, ModelConfig
from app.schemas.entities import (
    KnowledgeBaseCreate,
    KnowledgeBaseOut,
    KnowledgeBaseUpdate,
    Page,
)


router = APIRouter(prefix="/knowledge-bases", tags=["knowledge-bases"])


def _validate_embedding_config(db: DBSession, config_id: str | None) -> None:
    if config_id is None:
        return
    config = get_or_404(db, ModelConfig, config_id, "模型配置")
    if config.capability != ModelCapability.EMBEDDING:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={"code": "INVALID_MODEL_CAPABILITY", "message": "知识库只能绑定 Embedding 模型。"},
        )


def _serialize(db: DBSession, entity: KnowledgeBase) -> KnowledgeBaseOut:
    document_count = db.scalar(
        select(func.count(Document.id)).where(Document.knowledge_base_id == entity.id)
    ) or 0
    chunk_count = db.scalar(
        select(func.count(Chunk.id)).where(Chunk.knowledge_base_id == entity.id)
    ) or 0
    failed_count = db.scalar(select(func.count(Document.id)).where(Document.knowledge_base_id == entity.id, Document.status == DocumentStatus.FAILED)) or 0
    return KnowledgeBaseOut.model_validate(entity).model_copy(
        update={"document_count": document_count, "chunk_count": chunk_count, "failed_document_count": failed_count}
    )


@router.get("", response_model=Page[KnowledgeBaseOut])
def list_knowledge_bases(
    db: DBSession,
    q: str | None = None,
    status_filter: Annotated[KnowledgeBaseStatus | None, Query(alias="status")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[KnowledgeBaseOut]:
    statement = select(KnowledgeBase)
    count_statement = select(func.count(KnowledgeBase.id))
    filters = []
    if q:
        filters.append(
            or_(KnowledgeBase.name.ilike(f"%{q}%"), KnowledgeBase.description.ilike(f"%{q}%"))
        )
    if status_filter:
        filters.append(KnowledgeBase.status == status_filter)
    if filters:
        statement = statement.where(*filters)
        count_statement = count_statement.where(*filters)
    entities = db.scalars(
        statement.order_by(KnowledgeBase.updated_at.desc()).limit(limit).offset(offset)
    ).all()
    return Page(
        items=[_serialize(db, entity) for entity in entities],
        total=db.scalar(count_statement) or 0,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=KnowledgeBaseOut, status_code=status.HTTP_201_CREATED)
def create_knowledge_base(
    payload: KnowledgeBaseCreate, db: DBSession, _: ManagerRole
) -> KnowledgeBaseOut:
    _validate_embedding_config(db, payload.embedding_model_config_id)
    entity = KnowledgeBase(**payload.model_dump())
    db.add(entity)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "KNOWLEDGE_BASE_EXISTS", "message": "已存在同名知识库。"},
        ) from exc
    db.refresh(entity)
    return _serialize(db, entity)


@router.get("/{knowledge_base_id}", response_model=KnowledgeBaseOut)
def get_knowledge_base(knowledge_base_id: str, db: DBSession) -> KnowledgeBaseOut:
    return _serialize(db, get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库"))


@router.patch("/{knowledge_base_id}", response_model=KnowledgeBaseOut)
def update_knowledge_base(
    knowledge_base_id: str,
    payload: KnowledgeBaseUpdate,
    db: DBSession,
    _: ManagerRole,
) -> KnowledgeBaseOut:
    entity = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    changes = payload.model_dump(exclude_unset=True)
    if "embedding_model_config_id" in changes:
        _validate_embedding_config(db, changes["embedding_model_config_id"])
    if "parse_config" in changes and changes["parse_config"] != entity.parse_config:
        for document in db.scalars(select(Document).where(Document.knowledge_base_id == entity.id)).all():
            metadata = dict(document.source_metadata or {})
            if "chunk_config" not in metadata:
                metadata["chunk_config"] = dict(entity.parse_config or {})
                document.source_metadata = metadata
    for field, value in changes.items():
        setattr(entity, field, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "KNOWLEDGE_BASE_EXISTS", "message": "已存在同名知识库。"},
        ) from exc
    db.refresh(entity)
    return _serialize(db, entity)


@router.delete("/{knowledge_base_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_knowledge_base(
    knowledge_base_id: str, db: DBSession, _: ManagerRole
) -> Response:
    entity = get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

