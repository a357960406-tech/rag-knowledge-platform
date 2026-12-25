from fastapi import APIRouter

from app.api.routes import (
    agents,
    application_versions,
    builtin_tools,
    chunks,
    conversations,
    documents,
    evaluation_cases,
    evaluation_runs,
    insights,
    knowledge_bases,
    model_configs,
    pipeline,
    request_logs,
    storage_info,
    tasks,
    workflows,
)


api_router = APIRouter()
api_router.include_router(agents.router)
api_router.include_router(application_versions.router)
api_router.include_router(builtin_tools.router)
api_router.include_router(knowledge_bases.router)
api_router.include_router(documents.router)
api_router.include_router(chunks.router)
api_router.include_router(model_configs.router)
api_router.include_router(pipeline.router)
api_router.include_router(conversations.router)
api_router.include_router(request_logs.router)
api_router.include_router(storage_info.router)
api_router.include_router(evaluation_cases.router)
api_router.include_router(evaluation_runs.router)
api_router.include_router(insights.router)
api_router.include_router(tasks.router)
api_router.include_router(workflows.router)

