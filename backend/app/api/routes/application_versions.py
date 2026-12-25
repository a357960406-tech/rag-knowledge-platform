from datetime import datetime

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import AppSettings, DBSession, ManagerRole, get_or_404
from app.core.enums import ModelCapability
from app.models import ApplicationVersion, ConversationAgent, KnowledgeBase, ModelConfig, WorkflowDefinition
from app.services.model_runtime import default_model_config, model_spec
from app.services.vector_index import embedding_config

router = APIRouter(prefix='/agents/{agent_id}/versions', tags=['application-versions'])


class PublishInput(BaseModel):
    note: str = Field(default='', max_length=2000)


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_id: str
    version_number: int
    config: dict
    note: str
    created_at: datetime


def snapshot(agent: ConversationAgent) -> dict:
    return {key: getattr(agent, key) for key in ('name','description','system_prompt','knowledge_base_ids','llm_model_config_id','rerank_model_config_id','recall_count','result_count','use_rerank','application_type','application_settings')}


def check_publishable(agent: ConversationAgent, db: DBSession, settings: AppSettings, workflow: dict | None = None):
    if not agent.enabled or agent.application_type not in (None, 'knowledge_qa', 'report_writer'):
        raise HTTPException(422, detail='该应用类型尚未支持发布。')
    if agent.application_type == 'report_writer':
        from app.api.routes.workflows import Graph, order_graph
        if not workflow: raise HTTPException(422, detail='请先保存工作流。')
        graph = Graph.model_validate(workflow)
        try: order_graph(graph)
        except ValueError as exc: raise HTTPException(422, detail=str(exc)) from exc
        for node in graph.nodes:
            required = {'文本拼接': ('template',), '指定回复': ('text',), 'AI 对话': ('prompt',), '知识库搜索': ('kbId', 'query'), '导出文件': ('title', 'content')}.get(node.type, ())
            if any(not str(node.values.get(key, '')).strip() for key in required):
                raise HTTPException(422, detail=f'节点“{node.name}”存在未填写的配置。')
        if any(node.type == 'AI 对话' for node in graph.nodes):
            llm = db.get(ModelConfig, agent.llm_model_config_id) if agent.llm_model_config_id else default_model_config(db, ModelCapability.LLM)
            model_spec(llm, ModelCapability.LLM, settings)
        for node in graph.nodes:
            if node.type == '知识库搜索':
                kb_id = str(node.values.get('kbId', ''))
                if kb_id not in agent.knowledge_base_ids: raise HTTPException(422, detail='流程知识库未关联应用。')
                kb = get_or_404(db, KnowledgeBase, kb_id, '知识库')
                model_spec(embedding_config(db, kb), ModelCapability.EMBEDDING, settings)
                if node.values.get('rerank', False): model_spec(default_model_config(db, ModelCapability.RERANK), ModelCapability.RERANK, settings)
        return
    if not agent.knowledge_base_ids:
        raise HTTPException(422, detail='请先关联知识库。')
    llm = db.get(ModelConfig, agent.llm_model_config_id) if agent.llm_model_config_id else default_model_config(db, ModelCapability.LLM)
    model_spec(llm, ModelCapability.LLM, settings)
    if agent.use_rerank:
        rerank = db.get(ModelConfig, agent.rerank_model_config_id) if agent.rerank_model_config_id else default_model_config(db, ModelCapability.RERANK)
        model_spec(rerank, ModelCapability.RERANK, settings)
    for kb_id in agent.knowledge_base_ids:
        kb = get_or_404(db, KnowledgeBase, kb_id, '知识库')
        model_spec(embedding_config(db, kb), ModelCapability.EMBEDDING, settings)


@router.get('', response_model=list[VersionOut])
def list_versions(agent_id: str, db: DBSession):
    get_or_404(db, ConversationAgent, agent_id, '应用')
    return list(db.scalars(select(ApplicationVersion).where(ApplicationVersion.agent_id == agent_id).order_by(ApplicationVersion.version_number.desc())).all())


@router.post('', response_model=VersionOut)
def publish(agent_id: str, payload: PublishInput, db: DBSession, settings: AppSettings, _: ManagerRole):
    agent = get_or_404(db, ConversationAgent, agent_id, '应用')
    definition = db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.agent_id == agent_id))
    graph = definition.graph if definition and agent.application_type == 'report_writer' else None
    check_publishable(agent, db, settings, graph)
    number = (db.scalar(select(func.max(ApplicationVersion.version_number)).where(ApplicationVersion.agent_id == agent_id)) or 0) + 1
    config = snapshot(agent)
    if graph: config['workflow'] = graph
    if not config['llm_model_config_id']:
        llm = default_model_config(db, ModelCapability.LLM)
        config['llm_model_config_id'] = llm.id if llm else None
    if agent.use_rerank and not config['rerank_model_config_id']:
        rerank = default_model_config(db, ModelCapability.RERANK)
        config['rerank_model_config_id'] = rerank.id if rerank else None
    version = ApplicationVersion(agent_id=agent_id, version_number=number, config=config, note=payload.note)
    db.add(version)
    agent.published_version = number
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, detail='版本号冲突，请刷新后重试。') from exc
    db.refresh(version)
    return version


@router.post('/{version_number}/activate', response_model=VersionOut)
def activate(agent_id: str, version_number: int, db: DBSession, settings: AppSettings, _: ManagerRole):
    agent = get_or_404(db, ConversationAgent, agent_id, '应用')
    version = db.scalar(select(ApplicationVersion).where(ApplicationVersion.agent_id == agent_id, ApplicationVersion.version_number == version_number))
    if not version:
        raise HTTPException(404, detail='版本不存在。')
    # Validate the frozen configuration, not the current draft.
    from types import SimpleNamespace
    check_publishable(SimpleNamespace(**version.config, enabled=agent.enabled), db, settings, version.config.get('workflow'))
    agent.published_version = version_number
    db.commit()
    return version
