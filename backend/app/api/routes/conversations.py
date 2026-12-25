from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select

from app.api.dependencies import DBSession, get_or_404
from app.db.base import utc_now
from app.models import Conversation, ConversationAgent, KnowledgeBase, Message
from app.schemas.entities import (
    ConversationCreate,
    ConversationOut,
    ConversationUpdate,
    MessageCreate,
    MessageOut,
    Page,
)


router = APIRouter(prefix="/conversations", tags=["conversations"])


def _validate_knowledge_bases(db: DBSession, ids: list[str]) -> None:
    if not ids:
        return
    found = set(db.scalars(select(KnowledgeBase.id).where(KnowledgeBase.id.in_(ids))).all())
    missing = set(ids) - found
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail={
                "code": "INVALID_KNOWLEDGE_BASES",
                "message": "会话包含不存在的知识库。",
                "missing_ids": sorted(missing),
            },
        )


@router.get("", response_model=Page[ConversationOut])
def list_conversations(
    db: DBSession,
    anonymous_session_id: str,
    agent_id: str | None = None,
    published_version: int | None = None,
    draft_only: bool = False,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ConversationOut]:
    filters = [Conversation.anonymous_session_id == anonymous_session_id]
    if agent_id:
        filters.append(Conversation.agent_id == agent_id)
    if published_version is not None:
        filters.append(Conversation.published_version == published_version)
    elif draft_only:
        filters.append(Conversation.published_version.is_(None))
    items = db.scalars(
        select(Conversation)
        .where(*filters)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(Conversation.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post("", response_model=ConversationOut, status_code=status.HTTP_201_CREATED)
def create_conversation(payload: ConversationCreate, db: DBSession) -> Conversation:
    _validate_knowledge_bases(db, payload.selected_knowledge_base_ids)
    if payload.agent_id:
        agent = get_or_404(db, ConversationAgent, payload.agent_id, '应用')
        if payload.published_version and payload.published_version != agent.published_version:
            raise HTTPException(409, detail='应用发布版本已变化，请刷新后重试。')
    elif payload.published_version:
        raise HTTPException(422, detail='发布版本必须关联应用。')
    entity = Conversation(**payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/{conversation_id}", response_model=ConversationOut)
def get_conversation(conversation_id: str, db: DBSession) -> Conversation:
    return get_or_404(db, Conversation, conversation_id, "会话")


@router.patch("/{conversation_id}", response_model=ConversationOut)
def update_conversation(
    conversation_id: str, payload: ConversationUpdate, db: DBSession
) -> Conversation:
    entity = get_or_404(db, Conversation, conversation_id, "会话")
    changes = payload.model_dump(exclude_unset=True)
    if "selected_knowledge_base_ids" in changes:
        _validate_knowledge_bases(db, changes["selected_knowledge_base_ids"])
    for field, value in changes.items():
        setattr(entity, field, value)
    db.commit()
    db.refresh(entity)
    return entity


@router.delete("/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(conversation_id: str, db: DBSession) -> Response:
    entity = get_or_404(db, Conversation, conversation_id, "会话")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/{conversation_id}/messages", response_model=Page[MessageOut])
def list_messages(
    conversation_id: str,
    db: DBSession,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[MessageOut]:
    if db.get(Conversation, conversation_id) is None:
        if conversation_id == "demo" or conversation_id.startswith("agent-"):
            return Page(items=[], total=0, limit=limit, offset=offset)
        get_or_404(db, Conversation, conversation_id, "会话")
    filters = [Message.conversation_id == conversation_id]
    items = db.scalars(
        select(Message)
        .where(*filters)
        .order_by(Message.created_at)
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(Message.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post(
    "/{conversation_id}/messages",
    response_model=MessageOut,
    status_code=status.HTTP_201_CREATED,
)
def create_message(
    conversation_id: str, payload: MessageCreate, db: DBSession
) -> Message:
    conversation = get_or_404(db, Conversation, conversation_id, "会话")
    values = payload.model_dump()
    if values["total_tokens"] == 0:
        values["total_tokens"] = values["prompt_tokens"] + values["completion_tokens"]
    entity = Message(conversation_id=conversation.id, **values)
    db.add(entity)
    conversation.updated_at = utc_now()
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/messages/{message_id}", response_model=MessageOut)
def get_message(message_id: str, db: DBSession) -> Message:
    return get_or_404(db, Message, message_id, "消息")


@router.delete("/messages/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_message(message_id: str, db: DBSession) -> Response:
    entity = get_or_404(db, Message, message_id, "消息")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

