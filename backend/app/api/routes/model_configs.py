from typing import Annotated

from fastapi import APIRouter, Query, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.api.dependencies import AdminRole, AppSettings, DBSession, get_or_404
from app.core.crypto import SecretCipher
from app.core.enums import ModelCapability, ModelProvider, ModelStatus
from app.db.base import utc_now
from app.models import ModelConfig
from app.providers.base import ChatMessage, RerankCandidate
from app.services.model_runtime import model_factory, model_spec
from app.schemas.entities import ModelConfigCreate, ModelConfigOut, ModelConfigUpdate, Page


router = APIRouter(prefix="/model-configs", tags=["model-configs"])


def _apply_secret(
    entity: ModelConfig, api_key: object | None, settings: AppSettings
) -> None:
    if api_key is None:
        return
    value = api_key.get_secret_value()  # type: ignore[attr-defined]
    entity.encrypted_api_key = SecretCipher(settings.secret_key).encrypt(value)
    entity.api_key_last_four = value[-4:] if value else None


def _unset_other_defaults(db: DBSession, entity: ModelConfig) -> None:
    if entity.is_default:
        db.execute(
            update(ModelConfig)
            .where(
                ModelConfig.capability == entity.capability,
                ModelConfig.id != entity.id,
            )
            .values(is_default=False)
        )


@router.get("", response_model=Page[ModelConfigOut])
def list_model_configs(
    db: DBSession,
    _: AdminRole,
    provider: ModelProvider | None = None,
    capability: ModelCapability | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> Page[ModelConfigOut]:
    filters = []
    if provider:
        filters.append(ModelConfig.provider == provider)
    if capability:
        filters.append(ModelConfig.capability == capability)
    items = db.scalars(
        select(ModelConfig)
        .where(*filters)
        .order_by(ModelConfig.capability, ModelConfig.display_name)
        .limit(limit)
        .offset(offset)
    ).all()
    total = db.scalar(select(func.count(ModelConfig.id)).where(*filters)) or 0
    return Page(items=list(items), total=total, limit=limit, offset=offset)


@router.post("", response_model=ModelConfigOut, status_code=status.HTTP_201_CREATED)
def create_model_config(
    payload: ModelConfigCreate, db: DBSession, settings: AppSettings, _: AdminRole
) -> ModelConfig:
    values = payload.model_dump(exclude={"api_key"})
    entity = ModelConfig(**values)
    _apply_secret(entity, payload.api_key, settings)
    db.add(entity)
    try:
        db.flush()
        _unset_other_defaults(db, entity)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        from fastapi import HTTPException

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "MODEL_CONFIG_EXISTS", "message": "已存在同名模型配置。"},
        ) from exc
    db.refresh(entity)
    return entity


@router.get("/{config_id}", response_model=ModelConfigOut)
def get_model_config(config_id: str, db: DBSession, _: AdminRole) -> ModelConfig:
    return get_or_404(db, ModelConfig, config_id, "模型配置")


@router.patch("/{config_id}", response_model=ModelConfigOut)
def update_model_config(
    config_id: str,
    payload: ModelConfigUpdate,
    db: DBSession,
    settings: AppSettings,
    _: AdminRole,
) -> ModelConfig:
    entity = get_or_404(db, ModelConfig, config_id, "模型配置")
    changes = payload.model_dump(exclude_unset=True, exclude={"api_key"})
    for field, value in changes.items():
        setattr(entity, field, value)
    if "api_key" in payload.model_fields_set:
        _apply_secret(entity, payload.api_key, settings)
    try:
        db.flush()
        _unset_other_defaults(db, entity)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        from fastapi import HTTPException

        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "MODEL_CONFIG_EXISTS", "message": "已存在同名模型配置。"},
        ) from exc
    db.refresh(entity)
    return entity


@router.delete("/{config_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_model_config(config_id: str, db: DBSession, _: AdminRole) -> Response:
    entity = get_or_404(db, ModelConfig, config_id, "模型配置")
    db.delete(entity)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/{config_id}/test", response_model=ModelConfigOut)
async def test_model_config(
    config_id: str,
    db: DBSession,
    settings: AppSettings,
    _: AdminRole,
) -> ModelConfig:
    entity = get_or_404(db, ModelConfig, config_id, "模型配置")
    factory = model_factory(settings)
    try:
        spec = model_spec(entity, entity.capability, settings)
        if entity.capability == ModelCapability.LLM:
            await factory.create_chat(spec).complete(
                [ChatMessage("user", "请回复：连接成功")], max_tokens=16
            )
        elif entity.capability == ModelCapability.EMBEDDING:
            result = await factory.create_embedding(spec).embed(
                ["企业知识库连接测试"], input_type="query"
            )
            entity.dimensions = result.dimension
        elif entity.capability == ModelCapability.RERANK:
            await factory.create_rerank(spec).rerank(
                "连接测试",
                [RerankCandidate("test", "连接测试候选内容")],
                top_n=1,
            )
        else:
            # A valid 1x1 transparent PNG. Live Tongyi requests therefore test
            # the full OCR path without relying on a local OCR dependency.
            image = bytes.fromhex(
                "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                "0000000d49444154789c6360606060000000050001a5f645400000000049454e44ae426082"
            )
            await factory.create_ocr(spec).recognize(image, mime_type="image/png")
        entity.status = ModelStatus.AVAILABLE
        entity.last_error = None
    except Exception as exc:
        entity.status = ModelStatus.ERROR
        entity.last_error = str(exc)[:2000]
    entity.last_tested_at = utc_now()
    db.commit()
    db.refresh(entity)
    return entity

