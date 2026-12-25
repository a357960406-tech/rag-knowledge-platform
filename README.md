<div align="center">
  <p><img src="./assets/brand-bulb.svg" width="112" height="112" alt="知汇灯泡图标"></p>
  <h1>知汇 · 企业知识库中台 1.0</h1>
  <p><strong>文档导入 → 智能分段 → 知识检索 → Agent 问答 → 来源核验</strong></p>
  <p>面向企业内网的 RAG 知识中台，支持知识库构建、检索测试、应用调试与运行观测。</p>
  <p><a href="https://a357960406-tech.github.io/rag-knowledge-platform/">在线体验</a> · <a href="https://github.com/a357960406-tech/rag-knowledge-platform">项目仓库</a></p>
</div>

1.0 支持模型配置、创建知识库、导入文件、解析与分段、检索测试、在线问答、来源核验和运行日志。当前不包含登录系统，界面提供管理员、知识库管理人员和使用者三种体验角色，所有角色共享知识库。

## 当前能力

- 支持 PDF、DOCX、Markdown、TXT、XLSX、CSV、PNG、JPG/JPEG、WebP。
- 电子文档在本地解析；扫描件与图片通过可配置的通义 OCR 适配器处理。
- 文档导入后自动抽取时间、版本、主体、负责人、关键词、候选问题与摘要；结构化结果可人工校正，并作为独立索引片段参与检索。
- 知识库支持智能、长度、页、标题、正则和符号六种切块策略；默认设置用于新导入文件，每个文件可单独调整并重新处理，已有文件不随默认设置变更。Agent 共享绑定知识库的索引。
- LLM、Embedding、Rerank、OCR 可分别配置，支持 OpenRouter、AIHubMix 与通义百炼。
- 采用确定性的两阶段 RAG，支持混合召回、Rerank、上下文预算和服务端引用校验。
- 提供 AI 应用中心前端原型，覆盖企业知识问答、AI 客服、报告撰写和前端文案生成四类场景，并按场景配置标准工作流与业务规则。
- 企业知识问答已接通后端，可绑定知识库、提示词、LLM/Rerank 和召回参数并进入独立调试对话；其余三类应用待原型确认后再实现后端编排链路。
- 回答展示原文件和命中片段，并可打开原文件；界面不显示页码。
- 记录查询、回答、模型、Token、检索、重排、生成和总耗时。
- API Key 使用 AES-GCM 加密保存，接口只返回末四位。

## 本地开发

后端要求 Python 3.12：

```bash
cd backend
python3.12 -m venv .venv
.venv/bin/pip install -e '.[rag,test]'
cp .env.example .env
.venv/bin/uvicorn app.main:app --reload --port 8000
```

前端：

```bash
cd frontend-prototype
npm ci
cp .env.example .env.local
npm run dev
```

访问 `http://127.0.0.1:4173`，API 文档位于 `http://127.0.0.1:8000/docs`。

## 单机部署

复制根目录环境变量文件并替换密钥：

```bash
cp .env.example .env
docker compose up -d --build
```

默认通过 `http://服务器地址/` 访问。PostgreSQL、原文件、Redis 与 Qdrant 使用独立持久卷，便于后续迁移到托管数据库、对象存储和独立检索节点。

当前通用版在单进程内完成解析任务，并从 PostgreSQL 中的片段执行确定性混合检索；Redis 和 Qdrant 已在部署拓扑中预留。文档量或并发明确后，将任务执行切换到 Celery Worker、索引切换到 Qdrant，不改变前端与业务 API。

## 验证

```bash
cd backend && .venv/bin/pytest
cd frontend-prototype && npm run typecheck && npm run build
```

详细范围与技术取舍见 [需求与技术方案确认稿](docs/企业知识库中台1.0-需求与技术方案确认稿.md)，阶段状态见 [开发进度](docs/开发进度.md)。
