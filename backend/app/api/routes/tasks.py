from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, select

from app.api.dependencies import DBSession, ManagerRole, get_or_404
from app.core.enums import TaskStatus, TaskType
from app.models import Document, KnowledgeBase, TaskRecord
from app.schemas.entities import Page, TaskRecordCreate, TaskRecordOut, TaskRecordUpdate


router = APIRouter(prefix="/tasks", tags=["tasks"])


@router.get("", response_model=Page[TaskRecordOut])
def list_tasks(
    db: DBSession,
    _: ManagerRole,
    status_filter: Annotated[TaskStatus | None, Query(alias="status")] = None,
    task_type: TaskType | None = None,
    knowledge_base_id: str | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[TaskRecordOut]:
    filters = []
    if status_filter:
        filters.append(TaskRecord.status == status_filter)
    if task_type:
        filters.append(TaskRecord.task_type == task_type)
    if knowledge_base_id:
        filters.append(TaskRecord.knowledge_base_id == knowledge_base_id)
    items = db.scalars(
        select(TaskRecord)
        .where(*filters)
        .order_by(TaskRecord.updated_at.desc())
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(TaskRecord.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post("", response_model=TaskRecordOut, status_code=status.HTTP_201_CREATED)
def create_task(
    payload: TaskRecordCreate, db: DBSession, _: ManagerRole
) -> TaskRecord:
    if payload.knowledge_base_id:
        get_or_404(db, KnowledgeBase, payload.knowledge_base_id, "知识库")
    if payload.document_id:
        document = get_or_404(db, Document, payload.document_id, "文档")
        if payload.knowledge_base_id and document.knowledge_base_id != payload.knowledge_base_id:
            from fastapi import HTTPException

            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail={"code": "TASK_RESOURCE_MISMATCH", "message": "文档不属于指定知识库。"},
            )
    entity = TaskRecord(**payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return entity


@router.get("/{task_id}", response_model=TaskRecordOut)
def get_task(task_id: str, db: DBSession, _: ManagerRole) -> TaskRecord:
    return get_or_404(db, TaskRecord, task_id, "任务")


@router.patch("/{task_id}", response_model=TaskRecordOut)
def update_task(
    task_id: str, payload: TaskRecordUpdate, db: DBSession, _: ManagerRole
) -> TaskRecord:
    entity = get_or_404(db, TaskRecord, task_id, "任务")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(entity, field, value)
    db.commit()
    db.refresh(entity)
    return entity


@router.delete("/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: str, db: DBSession, _: ManagerRole) -> Response:
    entity = get_or_404(db, TaskRecord, task_id, "任务")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

