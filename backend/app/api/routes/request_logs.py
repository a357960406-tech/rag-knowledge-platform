from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, or_, select

from app.api.dependencies import AdminRole, DBSession, get_or_404
from app.core.enums import RequestStatus
from app.models import Conversation, RequestLog
from app.schemas.entities import Page, RequestLogCreate, RequestLogOut


router = APIRouter(prefix="/request-logs", tags=["request-logs"])


@router.get("", response_model=Page[RequestLogOut])
def list_request_logs(
    db: DBSession,
    _: AdminRole,
    q: str | None = None,
    status_filter: Annotated[RequestStatus | None, Query(alias="status")] = None,
    provider: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[RequestLogOut]:
    filters = []
    if q:
        filters.append(or_(RequestLog.query.ilike(f"%{q}%"), RequestLog.answer.ilike(f"%{q}%")))
    if status_filter:
        filters.append(RequestLog.status == status_filter)
    if provider:
        filters.append(RequestLog.provider == provider)
    items = db.scalars(
        select(RequestLog)
        .where(*filters)
        .order_by(RequestLog.created_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(RequestLog.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post("", response_model=RequestLogOut, status_code=status.HTTP_201_CREATED)
def create_request_log(
    payload: RequestLogCreate, db: DBSession, _: AdminRole
) -> RequestLog:
    if payload.conversation_id:
        get_or_404(db, Conversation, payload.conversation_id, "会话")
    values = payload.model_dump()
    if values["total_tokens"] == 0:
        values["total_tokens"] = values["prompt_tokens"] + values["completion_tokens"]
    entity = RequestLog(**values)
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/{log_id}", response_model=RequestLogOut)
def get_request_log(log_id: str, db: DBSession, _: AdminRole) -> RequestLog:
    return get_or_404(db, RequestLog, log_id, "请求日志")


@router.delete("/{log_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_request_log(log_id: str, db: DBSession, _: AdminRole) -> Response:
    entity = get_or_404(db, RequestLog, log_id, "请求日志")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

