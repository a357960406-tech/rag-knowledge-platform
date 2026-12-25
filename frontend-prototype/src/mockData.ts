import type { Citation, ChatMessage, KnowledgeBase, KnowledgeDocument, ModelConfig, RuntimeLog } from './types'

export const knowledgeBases: KnowledgeBase[] = [
  {
    id: 'kb-product',
    name: '产品与解决方案',
    description: '产品白皮书、功能说明、实施手册与常见问题',
    documentCount: 86,
    chunkCount: 1842,
    status: 'healthy',
    updatedAt: '10 分钟前',
    color: '#635bff',
    icon: '产',
  },
  {
    id: 'kb-hr',
    name: '人事制度',
    description: '员工手册、考勤、福利与行政制度',
    documentCount: 42,
    chunkCount: 736,
    status: 'healthy',
    updatedAt: '昨天 16:24',
    color: '#0f9f7a',
    icon: '人',
  },
  {
    id: 'kb-sales',
    name: '销售支持',
    description: '销售话术、行业案例、竞品资料与报价说明',
    documentCount: 57,
    chunkCount: 1104,
    status: 'updating',
    updatedAt: '正在更新',
    color: '#f59e0b',
    icon: '销',
  },
  {
    id: 'kb-service',
    name: '客户服务',
    description: '服务规范、工单手册与问题处理方案',
    documentCount: 38,
    chunkCount: 659,
    status: 'healthy',
    updatedAt: '2026-10-24',
    color: '#2980f0',
    icon: '客',
  },
  {
    id: 'kb-legal',
    name: '合规与法务',
    description: '合同模板、合规要求与数据安全规范',
    documentCount: 25,
    chunkCount: 428,
    status: 'healthy',
    updatedAt: '2026-10-23',
    color: '#64748b',
    icon: '法',
  },
]

export const documents: KnowledgeDocument[] = [
  { id: 'd1', name: '企业级知识库产品白皮书.pdf', type: 'PDF', size: '8.4 MB', chunks: 124, status: 'ready', updatedAt: '今天 09:42' },
  { id: 'd2', name: '产品功能说明与版本记录.docx', type: 'Word', size: '2.1 MB', chunks: 86, status: 'ready', updatedAt: '昨天 16:20' },
  { id: 'd3', name: '交付实施标准流程.xlsx', type: 'Excel', size: '684 KB', chunks: 42, status: 'ready', updatedAt: '昨天 11:06' },
  { id: 'd4', name: '私有化部署架构图.png', type: '图片', size: '3.2 MB', chunks: 8, status: 'processing', progress: 68, updatedAt: '处理中' },
  { id: 'd5', name: '历史版本兼容清单.csv', type: 'CSV', size: '92 KB', chunks: 0, status: 'failed', updatedAt: '今天 08:15' },
]

export const citations: Citation[] = [
  {
    id: 1,
    file: '企业级知识库产品白皮书.pdf',
    knowledgeBase: '产品与解决方案',
    score: 0.92,
    type: 'PDF',
    excerpt: '部署方案支持单机 Docker Compose 起步，并通过服务解耦预留数据库、向量检索和异步任务的横向扩展能力。',
  },
  {
    id: 2,
    file: '产品功能说明与版本记录.docx',
    knowledgeBase: '产品与解决方案',
    score: 0.87,
    type: 'Word',
    excerpt: '模型配置按 LLM、Embedding、Rerank 三类独立管理。切换模型时，无需修改知识问答页面的业务配置。',
  },
  {
    id: 3,
    file: '交付实施标准流程.xlsx',
    knowledgeBase: '产品与解决方案',
    score: 0.81,
    type: 'Excel',
    excerpt: '上线前依次完成资料导入、解析抽检、检索测试、模型连通性检查和问答验收。',
  },
]

export const initialMessages: ChatMessage[] = [
  {
    id: 'm1',
    role: 'assistant',
    content: '你好，我是企业知识助手。你可以选择一个或多个知识库，直接询问制度、产品、流程或业务资料。',
  },
  {
    id: 'm2',
    role: 'user',
    content: '我们的知识库平台如何从单机部署扩展？',
  },
  {
    id: 'm3',
    role: 'assistant',
    content: '第一阶段可以在单台服务器上用 Docker Compose 部署应用、PostgreSQL、Qdrant、Redis 和任务服务。数据与文件持久化到独立挂载目录。\n\n当文档量或并发增长后，可以逐步拆分数据库、向量库与任务 Worker，并增加应用实例。模型服务通过统一供应商适配层调用，因此扩容不会影响问答入口和知识库配置。',
    citations,
    meta: '用时 2.8 秒 · 1,246 Tokens',
  },
]

export const runtimeLogs: RuntimeLog[] = [
  { id: 'LOG-10241', query: '我们的知识库平台如何从单机部署扩展？', knowledgeBase: '产品与解决方案', model: 'qwen-plus', tokens: 1246, duration: 2.8, status: 'success', time: '10:32:18', retrievalMs: 184, rerankMs: 226, generationMs: 2130 },
  { id: 'LOG-10240', query: '试用期员工可以享受哪些福利？', knowledgeBase: '人事制度', model: 'qwen-plus', tokens: 862, duration: 1.9, status: 'success', time: '10:28:06', retrievalMs: 132, rerankMs: 196, generationMs: 1428 },
  { id: 'LOG-10239', query: '金融行业方案有哪些客户案例？', knowledgeBase: '销售支持', model: 'gpt-4.1-mini', tokens: 1584, duration: 3.4, status: 'success', time: '10:21:42', retrievalMs: 210, rerankMs: 284, generationMs: 2679 },
  { id: 'LOG-10238', query: '合同审批需要经过哪些负责人？', knowledgeBase: '合规与法务', model: 'qwen-plus', tokens: 0, duration: 1.2, status: 'failed', time: '10:18:23', retrievalMs: 320, rerankMs: 0, generationMs: 0 },
  { id: 'LOG-10237', query: '客户投诉升级处理时限是什么？', knowledgeBase: '客户服务', model: 'qwen-plus', tokens: 934, duration: 2.1, status: 'success', time: '10:12:57', retrievalMs: 148, rerankMs: 205, generationMs: 1680 },
]

export const modelConfigs: ModelConfig[] = [
  { key: '1', name: '通义主对话模型', provider: '通义百炼', type: 'LLM', modelId: 'qwen-plus', status: 'connected', isDefault: true },
  { key: '2', name: '知识向量模型', provider: '通义百炼', type: 'Embedding', modelId: 'text-embedding-v3', status: 'connected', isDefault: true },
  { key: '3', name: '检索重排模型', provider: '通义百炼', type: 'Rerank', modelId: 'gte-rerank-v2', status: 'connected', isDefault: true },
  { key: '4', name: '文档 OCR', provider: '通义百炼', type: 'OCR', modelId: 'qwen-vl-ocr', status: 'connected', isDefault: true },
  { key: '5', name: 'OpenRouter 备用模型', provider: 'OpenRouter', type: 'LLM', modelId: 'openai/gpt-4.1-mini', status: 'untested', isDefault: false },
]
