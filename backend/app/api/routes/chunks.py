import hashlib
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import DBSession, ManagerRole, get_or_404
from app.models import Chunk, Document, KnowledgeBase
from app.schemas.entities import ChunkCreate, ChunkOut, ChunkUpdate, Page
from app.services.chunking import estimate_tokens


router = APIRouter(tags=["chunks"])


@router.get("/knowledge-bases/{knowledge_base_id}/chunks", response_model=Page[ChunkOut])
def list_knowledge_chunks(
    knowledge_base_id: str, db: DBSession,
    q: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ChunkOut]:
    get_or_404(db, KnowledgeBase, knowledge_base_id, "知识库")
    filters = [Chunk.knowledge_base_id == knowledge_base_id]
    if q:
        filters.append(Chunk.content.ilike(f"%{q}%"))
    items = db.scalars(select(Chunk).where(*filters).order_by(Chunk.document_id, Chunk.ordinal).limit(limit).offset(offset)).all()
    total = db.scalar(select(func.count(Chunk.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.get("/documents/{document_id}/chunks", response_model=Page[ChunkOut])
def list_chunks(
    document_id: str,
    db: DBSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ChunkOut]:
    get_or_404(db, Document, document_id, "文档")
    items = db.scalars(
        select(Chunk)
        .where(Chunk.document_id == document_id)
        .order_by(Chunk.ordinal)
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(
        select(func.count(Chunk.id)).where(Chunk.document_id == document_id)
    ) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post(
    "/documents/{document_id}/chunks",
    response_model=ChunkOut,
    status_code=status.HTTP_201_CREATED,
)
def create_chunk(
    document_id: str, payload: ChunkCreate, db: DBSession, _: ManagerRole
) -> Chunk:
    document = get_or_404(db, Document, document_id, "文档")
    values = payload.model_dump()
    if values['ordinal'] is None:
        last = db.scalar(select(func.max(Chunk.ordinal)).where(Chunk.document_id == document.id))
        values['ordinal'] = (last if last is not None else -1) + 1
    if not values['token_count']:
        values['token_count'] = estimate_tokens(payload.content)
    if not values["content_hash"]:
        values["content_hash"] = hashlib.sha256(payload.content.encode("utf-8")).hexdigest()
    entity = Chunk(
        knowledge_base_id=document.knowledge_base_id, document_id=document.id, **values
    )
    db.add(entity)
    try:
        db.flush()
        document.chunk_count = db.scalar(
            select(func.count(Chunk.id)).where(Chunk.document_id == document.id)
        ) or 0
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "CHUNK_ORDINAL_EXISTS", "message": "该文档中已存在相同序号的知识片段。"},
        ) from exc
    db.refresh(entity)
    return entity


@router.get("/chunks/{chunk_id}", response_model=ChunkOut)
def get_chunk(chunk_id: str, db: DBSession) -> Chunk:
    return get_or_404(db, Chunk, chunk_id, "知识片段")


@router.patch("/chunks/{chunk_id}", response_model=ChunkOut)
def update_chunk(
    chunk_id: str, payload: ChunkUpdate, db: DBSession, _: ManagerRole
) -> Chunk:
    entity = get_or_404(db, Chunk, chunk_id, "知识片段")
    changes = payload.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(entity, field, value)
    if "content" in changes:
        entity.content_hash = hashlib.sha256(entity.content.encode("utf-8")).hexdigest()
        if 'token_count' not in changes:
            entity.token_count = estimate_tokens(entity.content)
        entity.locator = {key: value for key, value in entity.locator.items() if key not in {'parent_id', 'parent_content'}}
    db.commit()
    db.refresh(entity)
    return entity


@router.delete("/chunks/{chunk_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_chunk(chunk_id: str, db: DBSession, _: ManagerRole) -> Response:
    entity = get_or_404(db, Chunk, chunk_id, "知识片段")
    document_id = entity.document_id
    db.delete(entity)
    db.flush()
    document = db.get(Document, document_id)
    if document:
        document.chunk_count = db.scalar(
            select(func.count(Chunk.id)).where(Chunk.document_id == document_id)
        ) or 0
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

