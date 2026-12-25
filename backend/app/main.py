from __future__ import annotations

from collections.abc import AsyncIterator, Generator
from contextlib import asynccontextmanager
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import Engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.api.router import api_router
from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import (
    _enable_sqlite_foreign_keys,
    engine as default_engine,
    get_db,
)
from app import models  # noqa: F401  # register model metadata
from app.demo_seed import seed_demo_data
from app.services.model_runtime import ModelConfigurationError


def create_app(
    settings: Settings | None = None, db_engine: Engine | None = None
) -> FastAPI:
    settings = settings or get_settings()
    selected_engine = db_engine or default_engine
    if selected_engine.dialect.name == "sqlite" and not event.contains(
        selected_engine, "connect", _enable_sqlite_foreign_keys
    ):
        event.listen(selected_engine, "connect", _enable_sqlite_foreign_keys)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        if settings.auto_create_tables:
            Base.metadata.create_all(selected_engine)
        if settings.seed_demo:
            with Session(selected_engine) as seed_session:
                seed_demo_data(seed_session)
        yield

    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="企业知识库中台 1.0 的基础数据与管理 API",
        lifespan=lifespan,
    )
    application.state.settings = settings
    application.state.db_engine = selected_engine

    @application.exception_handler(ModelConfigurationError)
    async def model_configuration_error(_: Request, exc: ModelConfigurationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": {"code": "MODEL_NOT_CONFIGURED", "message": str(exc)}})

    if db_engine is not None:
        test_session_factory = sessionmaker(
            bind=selected_engine, class_=Session, expire_on_commit=False
        )

        def override_get_db() -> Generator[Session, None, None]:
            db = test_session_factory()
            try:
                yield db
            finally:
                db.close()

        application.dependency_overrides[get_db] = override_get_db

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Trace-ID", "X-Process-Time-Ms"],
    )

    @application.middleware("http")
    async def trace_requests(request: Request, call_next):  # type: ignore[no-untyped-def]
        trace_id = request.headers.get("X-Trace-ID") or uuid4().hex
        request.state.trace_id = trace_id
        started = perf_counter()
        response = await call_next(request)
        response.headers["X-Trace-ID"] = trace_id
        response.headers["X-Process-Time-Ms"] = f"{(perf_counter() - started) * 1000:.2f}"
        return response

    @application.exception_handler(RequestValidationError)
    async def validation_error_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content={
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "请求参数校验失败。",
                    "details": exc.errors(),
                    "trace_id": getattr(request.state, "trace_id", None),
                }
            },
        )

    def health_payload() -> dict[str, str]:
        with selected_engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return {"status": "ok", "database": "ok", "version": "0.1.0"}

    @application.get("/health", tags=["system"])
    def health() -> dict[str, str]:
        return health_payload()

    @application.get(f"{settings.api_prefix}/health", tags=["system"])
    def api_health() -> dict[str, str]:
        return health_payload()

    application.include_router(api_router, prefix=settings.api_prefix)
    return application


app = create_app()

