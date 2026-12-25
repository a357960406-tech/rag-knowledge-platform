from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from app.core.config import Settings
from app.main import create_app


@pytest.fixture
def client(tmp_path) -> Generator[TestClient, None, None]:
    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    settings = Settings(
        database_url="sqlite+pysqlite:///:memory:",
        secret_key="test-secret-key",
        storage_root=str(tmp_path / "storage"),
        auto_create_tables=True,
        allow_mock_models=True,
    )
    app = create_app(settings=settings, db_engine=engine)
    with TestClient(app) as test_client:
        yield test_client
    engine.dispose()


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return {"X-Role": "admin"}


@pytest.fixture
def manager_headers() -> dict[str, str]:
    return {"X-Role": "manager"}

