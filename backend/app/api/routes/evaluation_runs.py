from datetime import datetime
from uuid import uuid4

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.dependencies import AdminRole, AppSettings, DBSession, get_or_404
from app.api.routes.pipeline import chat
from app.api.routes.workflows import ExecutionInput, run_workflow
from app.models import ConversationAgent, EvaluationCase, EvaluationRun, WorkflowDefinition
from app.schemas.pipeline import ChatInput

router = APIRouter(prefix='/evaluation-runs', tags=['evaluation-runs'])


class RunInput(BaseModel):
    agent_id: str = Field(min_length=1, max_length=36)
    case_ids: list[str] = Field(min_length=1, max_length=10)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    agent_id: str
    agent_name: str
    status: str
    results: list[dict]
    created_at: datetime
    updated_at: datetime


@router.get('', response_model=list[RunOut])
def list_runs(db: DBSession, _: AdminRole):
    return list(db.scalars(select(EvaluationRun).order_by(EvaluationRun.created_at.desc()).limit(100)).all())


@router.post('', response_model=RunOut)
async def run_cases(payload: RunInput, request: Request, db: DBSession, settings: AppSettings, role: AdminRole):
    agent = get_or_404(db, ConversationAgent, payload.agent_id, '应用')
    if not agent.enabled:
        raise HTTPException(409, detail='该应用已停用。')
    if agent.application_type not in (None, 'knowledge_qa', 'report_writer'):
        raise HTTPException(422, detail='当前应用的执行流程尚未接入评测。')
    if agent.application_type == 'report_writer' and not db.scalar(select(WorkflowDefinition).where(WorkflowDefinition.agent_id == agent.id)):
        raise HTTPException(422, detail='请先保存应用工作流。')
    if agent.application_type != 'report_writer' and not agent.knowledge_base_ids:
        raise HTTPException(422, detail='应用尚未关联知识库。')
    if len(set(payload.case_ids)) != len(payload.case_ids):
        raise HTTPException(422, detail='评测用例不能重复。')
    cases = [get_or_404(db, EvaluationCase, case_id, '评测 Case') for case_id in payload.case_ids]
    snapshots = [{'case_id': case.id, 'query': case.query, 'kind': case.kind, 'expected': case.expected, 'original_answer': case.answer} for case in cases]
    run = EvaluationRun(agent_id=agent.id, agent_name=agent.name, status='running', results=[])
    db.add(run)
    db.commit()
    db.refresh(run)
    original_trace = getattr(request.state, 'trace_id', None)
    original_source = getattr(request.state, 'execution_source', None)
    try:
        for case in snapshots:
            trace_id = uuid4().hex
            request.state.trace_id = trace_id
            request.state.execution_source = 'evaluation'
            result = {**case, 'trace_id': trace_id}
            try:
                if agent.application_type == 'report_writer':
                    response = await run_workflow(payload.agent_id, ExecutionInput(query=case['query']), db, settings, role)
                    trace_id = response.id
                    if response.status != 'succeeded':
                        error = next((event.get('error') for event in response.events if event.get('status') == 'failed'), '工作流执行失败')
                        raise ValueError(str(error))
                    answer = response.output or ''
                    citations = [citation for event in response.events for citation in event.get('citations', [])]
                    conversation_id = None
                else:
                    response = await chat(ChatInput(agentId=payload.agent_id, query=case['query']), request, db, settings, role)
                    answer = response.message.content
                    citations = [item.model_dump(by_alias=True) for item in response.message.citations]
                    conversation_id = response.conversation_id
                expected = case['expected'].strip()
                result.update({'answer': answer, 'trace_id': trace_id, 'conversation_id': conversation_id, 'citations': citations, 'status': ('passed' if expected in answer else 'failed') if expected else 'unjudged'})
            except Exception as exc:
                db.rollback()
                detail = exc.detail if isinstance(exc, HTTPException) else str(exc)
                if isinstance(detail, dict):
                    detail = detail.get('message', '执行失败')
                result.update({'status': 'error', 'trace_id': trace_id, 'error': str(detail)[:2000]})
            run.results = [*run.results, result]
            db.commit()
        run.status = 'completed'
        db.commit()
        db.refresh(run)
        return run
    finally:
        request.state.trace_id = original_trace
        request.state.execution_source = original_source
