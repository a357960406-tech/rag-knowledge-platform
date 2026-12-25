from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.crypto import SecretCipher
from app.core.enums import ModelCapability, ModelStatus
from app.models import ModelConfig
from app.providers.factory import ModelClientFactory, ModelSpec


def default_model_config(db: Session, capability: ModelCapability) -> ModelConfig | None:
    return db.scalar(
        select(ModelConfig)
        .where(
            ModelConfig.capability == capability,
            ModelConfig.status != ModelStatus.DISABLED,
        )
        .order_by(ModelConfig.is_default.desc(), ModelConfig.created_at)
    )


def model_spec(
    config: ModelConfig | None,
    capability: ModelCapability,
    settings: Settings,
) -> ModelSpec:
    if config is None:
        if not settings.allow_mock_models:
            raise ModelConfigurationError(f"请先配置可用的 {capability.value} 模型。")
        return ModelSpec(
            provider="mock",
            capability=capability.value,
            model=f"mock-{capability.value}",
        )
    if config.status == ModelStatus.DISABLED:
        raise ModelConfigurationError(f"{config.display_name} 已停用，请选择可用模型。")
    api_key = ""
    if config.encrypted_api_key:
        api_key = SecretCipher(settings.secret_key).decrypt(config.encrypted_api_key)
    if not api_key and not settings.allow_mock_models:
        raise ModelConfigurationError(f"{config.display_name} 未配置 API 密钥，请先在模型配置中完善。")
    options = dict(config.settings or {})
    if config.dimensions:
        options.setdefault("dimension", config.dimensions)
    return ModelSpec(
        provider=config.provider.value,
        capability=capability.value,
        model=config.model_name,
        api_key=api_key,
        base_url=config.base_url,
        options=options,
    )


class ModelConfigurationError(ValueError):
    pass


def model_factory(settings: Settings) -> ModelClientFactory:
    return ModelClientFactory(allow_mock_without_key=settings.allow_mock_models)

