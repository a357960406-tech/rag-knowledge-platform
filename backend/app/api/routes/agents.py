from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import AppSettings, DBSession, ManagerRole, get_or_404
from app.core.enums import ModelCapability
from app.models import ConversationAgent, KnowledgeBase, ModelConfig
from app.schemas.entities import (
    ConversationAgentCreate,
    ConversationAgentOut,
    ConversationAgentUpdate,
    Page,
)


router = APIRouter(prefix="/agents", tags=["conversation-agents"])


def _validate_refs(
    db: DBSession,
    knowledge_base_ids: list[str],
    llm_model_config_id: str | None,
    rerank_model_config_id: str | None,
) -> None:
    found = set(
        db.scalars(
            select(KnowledgeBase.id).where(KnowledgeBase.id.in_(knowledge_base_ids))
        ).all()
    )
    if found != set(knowledge_base_ids):
        raise HTTPException(422, detail={"code": "INVALID_KNOWLEDGE_BASES", "message": "包含不存在的知识库。"})
    for config_id, capability, label in (
        (llm_model_config_id, ModelCapability.LLM, "LLM"),
        (rerank_model_config_id, ModelCapability.RERANK, "Rerank"),
    ):
        if config_id:
            config = get_or_404(db, ModelConfig, config_id, "模型配置")
            if config.capability != capability:
                raise HTTPException(422, detail={"code": "INVALID_MODEL_CAPABILITY", "message": f"{label} 配置类型不正确。"})


@router.get("", response_model=Page[ConversationAgentOut])
def list_agents(
    db: DBSession,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ConversationAgentOut]:
    items = db.scalars(
        select(ConversationAgent)
        .order_by(ConversationAgent.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    return Page(
        items=list(items),
        total=db.scalar(select(func.count(ConversationAgent.id))) or 0,
        limit=limit,
        offset=offset,
    )


@router.post("", response_model=ConversationAgentOut, status_code=status.HTTP_201_CREATED)
async def create_agent(
    payload: ConversationAgentCreate, db: DBSession, settings: AppSettings, _: ManagerRole
) -> ConversationAgent:
    _validate_refs(
        db,
        payload.knowledge_base_ids,
        payload.llm_model_config_id,
        payload.rerank_model_config_id,
    )
    values = payload.model_dump()
    values.pop("chunk_config")
    entity = ConversationAgent(**values)
    db.add(entity)
    try:
        db.flush()
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, detail={"code": "AGENT_EXISTS", "message": "已存在同名对话 Agent。"}) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(503, detail={"code": "AGENT_INDEX_BUILD_FAILED", "message": "独立索引构建失败，应用未创建；请检查文档和 OCR 配置后重试。"}) from exc
    db.refresh(entity)
    return entity


@router.get("/{agent_id}", response_model=ConversationAgentOut)
def get_agent(agent_id: str, db: DBSession) -> ConversationAgent:
    return get_or_404(db, ConversationAgent, agent_id, "对话 Agent")


@router.patch("/{agent_id}", response_model=ConversationAgentOut)
async def update_agent(
    agent_id: str,
    payload: ConversationAgentUpdate,
    db: DBSession,
    settings: AppSettings,
    _: ManagerRole,
) -> ConversationAgent:
    entity = get_or_404(db, ConversationAgent, agent_id, "对话 Agent")
    changes = payload.model_dump(exclude_unset=True)
    changes.pop("chunk_config", None)
    _validate_refs(
        db,
        changes.get("knowledge_base_ids", entity.knowledge_base_ids),
        changes.get("llm_model_config_id", entity.llm_model_config_id),
        changes.get("rerank_model_config_id", entity.rerank_model_config_id),
    )
    for key, value in changes.items():
        setattr(entity, key, value)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, detail={"code": "AGENT_EXISTS", "message": "已存在同名对话 Agent。"}) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(503, detail={"code": "AGENT_INDEX_BUILD_FAILED", "message": "独立索引构建失败，原有配置和索引保持不变；请检查文档和 OCR 配置后重试。"}) from exc
    db.refresh(entity)
    return entity


@router.delete("/{agent_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_agent(agent_id: str, db: DBSession, _: ManagerRole) -> Response:
    entity = get_or_404(db, ConversationAgent, agent_id, "对话 Agent")
    db.delete(entity)
    db.commit()
    return Response(status_code=204)
