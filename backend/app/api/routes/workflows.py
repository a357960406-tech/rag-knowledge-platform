from datetime import datetime
import re
import time
import hashlib
import inspect
from typing import Any, Literal
from types import SimpleNamespace

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.dependencies import AppSettings, CurrentRole, DBSession, ManagerRole, get_or_404
from app.core.enums import ModelCapability, RequestStatus, Role
from app.models import ApplicationVersion, ConversationAgent, ModelConfig, RequestLog, WorkflowDefinition, WorkflowExecution
from app.providers.base import ChatMessage
from app.schemas.pipeline import RetrievalSearchInput
from app.services.model_runtime import default_model_config, model_factory, model_spec
from app.api.routes.pipeline import search_knowledge_base
from app.api.routes.builtin_tools import WordInput, build_word
from app.storage.local import LocalObjectStorage

router = APIRouter(prefix='/agents/{agent_id}/workflow', tags=['workflow'])


class FlowNode(BaseModel):
    id: str = Field(min_length=1, max_length=120, pattern=r'^[A-Za-z0-9_-]+$')
    type: Literal['流程开始', '文本拼接', '指定回复', '知识库搜索', 'AI 对话', '导出文件']
    name: str = Field(min_length=1, max_length=120)
    x: float = 0
    y: float = 0
    values: dict[str, Any] = Field(default_factory=dict)
    summary: list[str] = Field(default_factory=list)


class FlowEdge(BaseModel):
    from_: str = Field(alias='from')
    to: str


class Graph(BaseModel):
    nodes: list[FlowNode] = Field(min_length=2, max_length=50)
    edges: list[FlowEdge] = Field(min_length=1, max_length=100)


class ExecutionInput(BaseModel):
    query: str = Field(min_length=1, max_length=8000)
    use_published: bool = False
    anonymous_session_id: str | None = Field(default=None, max_length=120)
    expected_version: int | None = Field(default=None, ge=1)


class ExecutionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_id: str
    status: str
    published_version: int | None
    query: str
    output: str | None
    events: list[dict[str, Any]]
    created_at: datetime


def order_graph(graph: Graph) -> list[FlowNode]:
    nodes = {node.id: node for node in graph.nodes}
    if len(nodes) != len(graph.nodes) or len({node.name for node in graph.nodes}) != len(graph.nodes):
        raise ValueError('节点 ID 与名称必须唯一。')
    starts = [node for node in graph.nodes if node.type == '流程开始']
    ends = [node for node in graph.nodes if node.type == '指定回复']
    if len(starts) != 1 or len(ends) != 1:
        raise ValueError('流程必须包含一个开始节点和一个指定回复节点。')
    incoming = {key: 0 for key in nodes}
    adjacent: dict[str, list[str]] = {key: [] for key in nodes}
    seen = set()
    for edge in graph.edges:
        pair = (edge.from_, edge.to)
        if edge.from_ not in nodes or edge.to not in nodes or pair in seen:
            raise ValueError('连线引用不存在的节点或重复。')
        seen.add(pair)
        incoming[edge.to] += 1
        adjacent[edge.from_].append(edge.to)
    if incoming[starts[0].id] or adjacent[ends[0].id]:
        raise ValueError('开始节点不能有入线，回复节点不能有出线。')
    queue = [node.id for node in graph.nodes if incoming[node.id] == 0]
    if queue != [starts[0].id]:
        raise ValueError('所有节点必须从开始节点连接。')
    order = []
    while queue:
        node_id = queue.pop(0)
        order.append(nodes[node_id])
        for target in adjacent[node_id]:
            incoming[target] -= 1
            if incoming[target] == 0:
                queue.append(target)
    if len(order) != len(nodes):
        raise ValueError('当前流程不支持循环连线。')
    reachable = set()
    def visit(node_id):
        if node_id in reachable: return
        reachable.add(node_id)
        for target in adjacent[node_id]: visit(target)
    visit(starts[0].id)
    if len(reachable) != len(nodes):
        raise ValueError('存在未连接节点。')
    reverse = {key: [] for key in nodes}
    for origin, targets in adjacent.items():
        for target in targets: reverse[target].append(origin)
    reaches_end = set()
    def back(node_id):
        if node_id in reaches_end: return
        reaches_end.add(node_id)
        for origin in reverse[node_id]: back(origin)
    back(ends[0].id)
    if len(reaches_end) != len(nodes):
        raise ValueError('所有节点必须连接到指定回复。')
    return order


def render_template(template: str, values: dict[str, str]) -> str:
    def replace(match):
        key = match.group(1).strip()
        if key not in values:
            raise ValueError(f'变量不存在或尚未执行：{key}')
        return values[key]
    return re.sub(r'\{\{\s*(.*?)\s*\}\}', replace, template)


@router.get('')
def get_workflow(agent_id: str, db: DBSession, _: ManagerRole):
    get_or_404(db, ConversationAgent, agent_id, '应用')
    entity = db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.agent_id == agent_id))
    return {'graph': entity.graph if entity else None}


@router.put('')
def save_workflow(agent_id: str, graph: Graph, db: DBSession, _: ManagerRole):
    get_or_404(db, ConversationAgent, agent_id, '应用')
    try: order_graph(graph)
    except ValueError as exc: raise HTTPException(422, detail=str(exc)) from exc
    entity = db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.agent_id == agent_id))
    if not entity:
        entity = WorkflowDefinition(agent_id=agent_id)
        db.add(entity)
    entity.graph = graph.model_dump(by_alias=True)
    db.commit()
    return {'graph': entity.graph}


@router.post('/run', response_model=ExecutionOut)
async def run_workflow(agent_id: str, payload: ExecutionInput, db: DBSession, settings: AppSettings, role: CurrentRole):
    agent = get_or_404(db, ConversationAgent, agent_id, '应用')
    if not agent.enabled: raise HTTPException(409, detail='应用已停用。')
    version_number = agent.published_version if payload.use_published else None
    if payload.use_published:
        if not version_number or not payload.anonymous_session_id: raise HTTPException(409, detail='应用尚未发布或缺少浏览器会话。')
        if payload.expected_version != version_number: raise HTTPException(409, detail='应用发布版本已变化，请刷新后重试。')
        version = db.scalar(select(ApplicationVersion).where(ApplicationVersion.agent_id == agent_id, ApplicationVersion.version_number == version_number))
        if not version or not version.config.get('workflow'): raise HTTPException(409, detail='发布版本没有工作流。')
        graph = version.config['workflow']
        agent = SimpleNamespace(id=agent.id, enabled=agent.enabled, **version.config)
    else:
        if role == Role.USER: raise HTTPException(403, detail='使用者无法运行草稿流程。')
        definition = db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.agent_id == agent_id))
        if not definition: raise HTTPException(409, detail='请先保存工作流。')
        graph = definition.graph
    try: order = order_graph(Graph.model_validate(graph))
    except ValueError as exc: raise HTTPException(422, detail=str(exc)) from exc
    execution = WorkflowExecution(agent_id=agent_id, status='running', query=payload.query, events=[], published_version=version_number, anonymous_session_id=payload.anonymous_session_id)
    db.add(execution); db.commit(); db.refresh(execution)
    values = {'流程开始.用户问题': payload.query}
    for node in order:
        started = time.perf_counter()
        try:
            extra: dict[str, Any] = {}
            if node.type == '流程开始': result = payload.query
            elif node.type == '知识库搜索':
                kb_id = str(node.values.get('kbId', ''))
                if not kb_id or kb_id not in agent.knowledge_base_ids:
                    raise ValueError('请选择应用已关联的知识库。')
                template = str(node.values.get('query', '{{流程开始.用户问题}}'))
                search_query = render_template(template, values)
                extra['resolved_input'] = search_query
                result_set = await search_knowledge_base(kb_id, RetrievalSearchInput(query=search_query, rerank=bool(node.values.get('rerank', False))), db, settings)
                extra['citations'] = [item.model_dump(by_alias=True) for item in result_set.items]
                result = '\n\n'.join(f"[S{index}] {item.file}\n{item.excerpt}" for index, item in enumerate(result_set.items, 1))
            elif node.type == 'AI 对话':
                template = str(node.values.get('prompt', ''))
                if not template.strip(): raise ValueError('AI 对话提示词不能为空。')
                prompt = render_template(template, values)
                extra['resolved_input'] = prompt
                extra['system_prompt'] = agent.system_prompt or '请准确完成用户给出的任务。'
                llm = db.get(ModelConfig, agent.llm_model_config_id) if agent.llm_model_config_id else default_model_config(db, ModelCapability.LLM)
                model = model_factory(settings).create_chat(model_spec(llm, ModelCapability.LLM, settings))
                response = await model.complete([ChatMessage('system', agent.system_prompt or '请准确完成用户给出的任务。'), ChatMessage('user', prompt)])
                result = response.content
                extra.update({'provider':model.provider, 'model':response.resolved_model or response.model, 'prompt_tokens':response.usage.prompt_tokens, 'completion_tokens':response.usage.completion_tokens, 'total_tokens':response.usage.total_tokens, 'token_estimated':response.usage.estimated})
            elif node.type == '导出文件':
                template = str(node.values.get('content', ''))
                title = render_template(str(node.values.get('title', '报告')), values).strip()
                content = render_template(template, values).strip()
                if not title or not content: raise ValueError('导出文件的标题和内容不能为空。')
                buffer = build_word(WordInput(title=title, content=content))
                safe_id = hashlib.sha256(node.id.encode()).hexdigest()[:24]
                file_key = f'workflow-exports/{execution.id}/{safe_id}.docx'
                LocalObjectStorage(settings.storage_root).put(file_key, buffer)
                result = f'{title}.docx'
                extra.update({'file_key': file_key, 'file_name': result, 'resolved_input': content})
            else:
                template = str(node.values.get('template' if node.type == '文本拼接' else 'text', ''))
                if not template.strip(): raise ValueError('节点内容不能为空。')
                result = render_template(template, values)
            values[f'{node.name}.结果'] = result
            event = {'node_id': node.id, 'node_name': node.name, 'type': node.type, 'status': 'success', 'input': payload.query if node.type == '流程开始' else template, 'output': result, 'duration_ms': round((time.perf_counter()-started)*1000, 2), **extra}
            execution.events = [*execution.events, event]
            if node.type == '指定回复': execution.output = result
            db.commit()
        except Exception as exc:
            db.rollback()
            db.refresh(execution)
            detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
            if isinstance(detail, dict): detail = detail.get('message', '节点执行失败')
            execution.events = [*execution.events, {'node_id': node.id, 'node_name':node.name, 'type':node.type, 'status':'failed', 'error':str(detail)[:2000], 'duration_ms':round((time.perf_counter()-started)*1000, 2)}]
            execution.status='failed'; _record_execution(db, execution, agent, role); db.commit(); db.refresh(execution); return execution
    execution.status='succeeded'; _record_execution(db, execution, agent, role); db.commit(); db.refresh(execution); return execution


def _record_execution(db: DBSession, execution: WorkflowExecution, agent: Any, role: Role) -> None:
    events = execution.events
    models = [event for event in events if event.get('type') == 'AI 对话' and event.get('status') == 'success']
    failed = next((event for event in events if event.get('status') == 'failed'), None)
    try:
        code = inspect.getsource(run_workflow)
    except (OSError, TypeError):
        code = None
    db.add(RequestLog(
        trace_id=execution.id, anonymous_session_id=execution.anonymous_session_id,
        display_role=role, query=execution.query, answer=execution.output,
        knowledge_base_ids=list(agent.knowledge_base_ids),
        provider=models[0].get('provider') if len(models) == 1 else None,
        model_name=models[0].get('model') if len(models) == 1 else None,
        status=RequestStatus.FAILED if failed else RequestStatus.SUCCESS,
        prompt_tokens=sum(event.get('prompt_tokens', 0) for event in models),
        completion_tokens=sum(event.get('completion_tokens', 0) for event in models),
        total_tokens=sum(event.get('total_tokens', 0) for event in models),
        token_estimated=any(event.get('token_estimated', False) for event in models),
        total_ms=round(sum(event.get('duration_ms', 0) for event in events)),
        error_code='WORKFLOW_NODE_FAILED' if failed else None,
        error_message=failed.get('error') if failed else None,
        details={'agent_id':execution.agent_id, 'published_version':execution.published_version,
                 'execution_source':'workflow' if execution.published_version else 'workflow_debug',
                 'workflow_events':events, 'workflow_executor_code':code,
                 'workflow_executor_code_sha256':hashlib.sha256(code.encode()).hexdigest() if code else None},
    ))


@router.get('/runs', response_model=list[ExecutionOut])
def workflow_runs(agent_id: str, db: DBSession, _: ManagerRole):
    get_or_404(db, ConversationAgent, agent_id, '应用')
    return list(db.scalars(select(WorkflowExecution).where(WorkflowExecution.agent_id == agent_id).order_by(WorkflowExecution.created_at.desc()).limit(100)).all())


@router.get('/sessions', response_model=list[ExecutionOut])
def workflow_sessions(agent_id: str, anonymous_session_id: str, expected_version: int, db: DBSession, _: CurrentRole):
    agent = get_or_404(db, ConversationAgent, agent_id, '应用')
    if not agent.published_version: return []
    if expected_version != agent.published_version: raise HTTPException(409, detail='应用发布版本已变化，请刷新后重试。')
    return list(db.scalars(select(WorkflowExecution).where(WorkflowExecution.agent_id == agent_id, WorkflowExecution.published_version == agent.published_version, WorkflowExecution.anonymous_session_id == anonymous_session_id).order_by(WorkflowExecution.created_at.desc()).limit(100)).all())


@router.get('/runs/{run_id}/files/{node_id}')
def workflow_file(agent_id: str, run_id: str, node_id: str, db: DBSession, settings: AppSettings, role: CurrentRole):
    run = get_or_404(db, WorkflowExecution, run_id, '工作流运行')
    if run.agent_id != agent_id: raise HTTPException(404, detail='文件不存在。')
    if role == Role.USER and run.published_version is None: raise HTTPException(403, detail='无法读取草稿流程文件。')
    event = next((item for item in run.events if item.get('node_id') == node_id and item.get('file_key')), None)
    if not event: raise HTTPException(404, detail='文件不存在。')
    storage = LocalObjectStorage(settings.storage_root)
    path = storage.local_path(event['file_key'])
    if not path.is_file(): raise HTTPException(404, detail='文件不存在或已删除。')
    return FileResponse(path, media_type='application/vnd.openxmlformats-officedocument.wordprocessingml.document', filename=event['file_name'])
