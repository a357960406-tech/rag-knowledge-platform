from collections.abc import Callable
from typing import Annotated, TypeVar

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.enums import Role
from app.core.config import Settings
from app.db.session import get_db


DBSession = Annotated[Session, Depends(get_db)]


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


AppSettings = Annotated[Settings, Depends(get_app_settings)]


def get_current_role(x_role: Annotated[str, Header()] = Role.USER.value) -> Role:
    normalized = x_role.strip().lower()
    if normalized == "manager":
        normalized = Role.KNOWLEDGE_MANAGER.value
    try:
        return Role(normalized)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "INVALID_ROLE",
                "message": "X-Role 必须是 admin、knowledge_manager（或 manager）或 user。",
            },
        ) from exc


CurrentRole = Annotated[Role, Depends(get_current_role)]


def require_roles(*allowed: Role) -> Callable[[Role], Role]:
    def dependency(role: CurrentRole) -> Role:
        if role not in allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail={"code": "FORBIDDEN", "message": "当前体验角色无权执行此操作。"},
            )
        return role

    return dependency


ManagerRole = Annotated[
    Role, Depends(require_roles(Role.ADMIN, Role.KNOWLEDGE_MANAGER))
]
AdminRole = Annotated[Role, Depends(require_roles(Role.ADMIN))]


ModelT = TypeVar("ModelT")


def get_or_404(db: Session, model: type[ModelT], entity_id: str, label: str) -> ModelT:
    entity = db.get(model, entity_id)
    if entity is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "NOT_FOUND", "message": f"{label}不存在或已删除。"},
        )
    return entity

