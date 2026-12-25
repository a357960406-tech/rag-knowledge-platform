from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from app.api.dependencies import AdminRole, DBSession, get_or_404
from app.models import EvaluationCase, RequestLog

router = APIRouter(prefix="/evaluation-cases", tags=["evaluation-cases"])


class CaseInput(BaseModel):
    log_id: str = Field(min_length=1, max_length=36)
    kind: Literal["Good Case", "Bad Case"]
    note: str = Field(default="", max_length=20000)
    expected: str = Field(default="", max_length=20000)


class CaseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    log_id: str
    trace_id: str
    query: str
    answer: str | None
    kind: str
    note: str
    expected: str
    created_at: datetime
    updated_at: datetime


@router.get("", response_model=list[CaseOut])
def list_cases(db: DBSession, _: AdminRole):
    return list(db.scalars(select(EvaluationCase).order_by(EvaluationCase.created_at.desc())).all())


@router.put("", response_model=CaseOut)
def save_case(payload: CaseInput, db: DBSession, _: AdminRole):
    case = db.scalar(select(EvaluationCase).where(EvaluationCase.log_id == payload.log_id))
    if case is None:
        log = get_or_404(db, RequestLog, payload.log_id, "请求日志")
        case = EvaluationCase(log_id=log.id, trace_id=log.trace_id, query=log.query, answer=log.answer, kind=payload.kind)
        db.add(case)
    case.kind, case.note, case.expected = payload.kind, payload.note, payload.expected
    db.commit()
    db.refresh(case)
    return case


@router.delete("/{case_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_case(case_id: str, db: DBSession, _: AdminRole):
    case = get_or_404(db, EvaluationCase, case_id, "评测 Case")
    db.delete(case)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
