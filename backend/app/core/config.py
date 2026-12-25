from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_prefix="KH_",
        extra="ignore",
        case_sensitive=False,
    )

    app_name: str = "企业知识库中台 API"
    environment: str = "development"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./knowledge_hub.db"
    secret_key: str = "change-this-in-production"
    storage_root: str = "./data/storage"
    max_upload_mb: int = 50
    cors_origins: list[str] = Field(
        default_factory=lambda: [
            "http://localhost:5173",
            "http://127.0.0.1:5173",
            "http://localhost:4173",
            "http://127.0.0.1:4173",
        ]
    )
    sql_echo: bool = False
    auto_create_tables: bool = True
    seed_demo: bool = False
    allow_mock_models: bool = False

    @property
    def is_sqlite(self) -> bool:
        return self.database_url.startswith("sqlite")


@lru_cache
def get_settings() -> Settings:
    return Settings()

