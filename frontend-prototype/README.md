# 知汇 · 企业知识库中台 1.0 前端原型

这是企业知识库中台 1.0 前端，使用 React、TypeScript、Vite、Ant Design 和 TanStack Query 构建。页面支持真实 API 与 Mock 双模式；开发演示可自动回退 Mock，部署构建默认关闭回退并使用真实后端。

## 已覆盖流程

- 管理员、知识库管理人员、使用者三种角色切换与菜单边界
- 工作台数据概览、知识库状态和近期处理任务
- 知识库列表、文档导入、解析状态、失败重试、知识片段浏览
- 混合检索与 Rerank 效果测试
- 在线对话、知识库选择、回答引用和原文件入口
- OpenRouter、AIHubMix、通义百炼模型配置流程
- LLM、Embedding、Rerank、OCR 模型连通性测试
- 对话内容、Token、总耗时和分阶段耗时日志

## 本地运行

```bash
npm install
npm run dev
```

默认访问地址为 `http://127.0.0.1:4173/`。

## 连接后端

复制 `.env.example` 为 `.env.local`，设置后端 API 地址：

```bash
VITE_API_BASE_URL=http://127.0.0.1:8000/api/v1
VITE_API_MODE=auto
```

- 未设置 `VITE_API_BASE_URL` 或使用 `VITE_API_MODE=mock`：始终使用 Mock 数据。
- `VITE_API_MODE=auto`：请求真实 API；后端不可用时自动进入离线演示，并每 30 秒重新探测 `/health`。
- `VITE_API_MODE=real`：优先请求真实 API。默认仍允许 Mock 回退；将 `VITE_API_FALLBACK_TO_MOCK=false` 可关闭回退。

前端当前约定的主要接口：

```text
GET    /health
GET    /knowledge-bases
POST   /knowledge-bases
GET    /knowledge-bases/:id/documents
POST   /knowledge-bases/:id/documents
POST   /knowledge-bases/:id/documents/:documentId/retry
POST   /knowledge-bases/:id/search
GET    /conversations/:id/messages
POST   /chat
GET    /model-configs
POST   /model-configs
POST   /model-configs/:id/test
GET    /request-logs
```

接口可直接返回业务数据，也可以使用 `{ "data": ... }` 包装；列表同时兼容数组和 `{ "items": [...] }`。
界面选择的体验角色保存在 `sessionStorage` 的 `kh-role` 中，请求会自动携带 `X-Role`；“知识库管理人员”会映射为后端角色值 `knowledge_manager`。

## 检查与构建

```bash
npm run typecheck
npm run build
```

后端和 RAG 主链路已经接通。方案文档位于上一级目录的 `docs/企业知识库中台1.0-需求与技术方案确认稿.md`。
