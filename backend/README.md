# 企业知识库中台 API

当前目录提供 1.0 后端：FastAPI、SQLAlchemy 2、Alembic、体验角色权限、模型密钥加密、文档解析与分段、模型适配、两阶段 RAG、来源引用、原文件服务、运行日志及自动化测试。开发环境默认使用 SQLite；把 `KH_DATABASE_URL` 改为 PostgreSQL DSN 后可直接复用同一套模型与迁移。

## 本地启动

需要 Python 3.12。当前 Codex 工作区可使用：

```bash
cd backend
/Users/apple/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/bin/python3 -m venv .venv
.venv/bin/python -m pip install -e '.[test]'
cp .env.example .env
.venv/bin/alembic upgrade head
.venv/bin/python scripts/seed_demo.py
.venv/bin/uvicorn app.main:app --reload --port 8000
```

健康检查：

- `GET http://127.0.0.1:8000/health`
- `GET http://127.0.0.1:8000/api/v1/health`

交互文档位于 `http://127.0.0.1:8000/docs`。

开发环境默认 `KH_AUTO_CREATE_TABLES=true`，因此空 SQLite 数据库可直接启动。正式部署应设置为 `false`，并在发布流程显式执行 `alembic upgrade head`。

如希望每次启动空数据库时自动写入演示数据，可设置 `KH_SEED_DEMO=true`。`scripts/seed_demo.py` 也可单独运行，并且重复运行不会重复写入。

## 配置

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `KH_DATABASE_URL` | `sqlite:///./knowledge_hub.db` | PostgreSQL 示例：`postgresql+psycopg://user:pass@db:5432/knowledge_hub` |
| `KH_SECRET_KEY` | 开发占位值 | 用于 AES-GCM 加密模型密钥；生产必须替换并妥善管理 |
| `KH_STORAGE_ROOT` | `./data/storage` | 本地对象存储根目录 |
| `KH_MAX_UPLOAD_MB` | `50` | 单文件大小上限 |
| `KH_CORS_ORIGINS` | 本地 5173/4173 | JSON 数组格式的前端来源 |
| `KH_AUTO_CREATE_TABLES` | `true` | 开发启动时自动建表 |
| `KH_SEED_DEMO` | `false` | 启动时写入幂等演示数据 |

## 角色

管理接口通过 `X-Role` 请求头执行体验角色检查：

- `admin`：全部接口，包括模型配置和全局请求日志。
- `knowledge_manager` 或前端别名 `manager`：知识库、文档、片段和任务管理。
- `user`：读取知识库和使用会话；省略请求头时采用此角色。

该检查只能降低误操作，不能构成身份鉴权。1.0 仍应部署在可信内网或外层访问控制之后。

## 已实现端点

除根健康检查外，业务端点都位于 `/api/v1`：

| 方法与路径 | 用途 |
| --- | --- |
| `GET /health`、`GET /api/v1/health` | 应用与数据库健康检查 |
| `GET/POST /knowledge-bases` | 查询、创建知识库 |
| `GET/PATCH/DELETE /knowledge-bases/{id}` | 知识库详情、修改、删除 |
| `GET/POST /knowledge-bases/{id}/documents` | 文档列表、multipart 多文件导入；兼容 JSON 元数据注册 |
| `POST /knowledge-bases/{id}/documents/{documentId}/retry` | 失败文档重新解析与构建 |
| `POST /knowledge-bases/{id}/search` | 混合召回与 Rerank 检索测试 |
| `GET/PATCH/DELETE /documents/{id}` | 文档详情、状态修改、删除 |
| `GET /documents/{id}/content` | 打开或下载原文件 |
| `GET/POST /documents/{id}/chunks` | 文档片段列表、创建片段 |
| `GET/PATCH/DELETE /chunks/{id}` | 片段详情、修正、删除 |
| `GET/POST /model-configs` | 模型配置列表、创建（管理员） |
| `GET/PATCH/DELETE /model-configs/{id}` | 模型配置详情、修改、删除 |
| `POST /model-configs/{id}/test` | LLM、Embedding、Rerank、OCR 连通性测试 |
| `GET/POST /conversations` | 按匿名浏览器会话查询、创建会话 |
| `GET/PATCH/DELETE /conversations/{id}` | 会话详情、修改、删除 |
| `GET/POST /conversations/{id}/messages` | 消息列表、创建消息 |
| `POST /chat` | 两阶段 RAG 问答、来源校验、消息及日志持久化 |
| `GET/DELETE /conversations/messages/{id}` | 消息详情、删除 |
| `GET/POST /request-logs` | 全局请求日志列表、写入（管理员） |
| `GET/DELETE /request-logs/{id}` | 请求日志详情、删除 |
| `GET/POST /tasks` | 任务列表、创建 |
| `GET/PATCH/DELETE /tasks/{id}` | 任务详情、状态更新、删除 |

分页列表统一返回：

```json
{
  "items": [],
  "total": 0,
  "limit": 50,
  "offset": 0
}
```

模型配置的 `api_key` 是只写字段。数据库仅保存 AES-GCM 密文与末四位，所有响应和 OpenAPI 响应模型均不包含明文或密文字段。

`POST /knowledge-bases/{id}/documents` 接收 multipart `files`，完成格式检测、对象存储、解析、OCR、结构化分段、Embedding 验证和索引状态持久化。开发与小规模单机环境采用进程内执行，便于零依赖启动；面向大批量文档时应切换到独立 Worker。

## 数据模型

- `knowledge_bases`：解析/检索配置、Embedding 配置、活动索引版本。
- `documents`：文件元数据、内容哈希、处理状态、进度与错误。
- `chunks`：规范化文本、Token、标题路径和内部来源定位信息。
- `model_configs`：供应商、能力类型、模型与加密凭据。
- `conversations` / `messages`：匿名浏览器会话、多轮消息和服务端来源引用。
- `request_logs`：查询、回答、Token、引用数和各阶段耗时。
- `task_records`：导入、重跑、索引重建和模型测试任务状态。

## 验证

```bash
.venv/bin/pytest
KH_DATABASE_URL=sqlite:////tmp/knowledge_hub_migration_test.db .venv/bin/alembic upgrade head
```

API 测试使用内存 SQLite，覆盖角色限制、CRUD、文件上传与原文读取、解析分段、检索、问答引用、模型连通性降级、Token 汇总、请求日志和任务状态。外部 PostgreSQL、Redis、Qdrant 与模型服务不参与基础测试。

