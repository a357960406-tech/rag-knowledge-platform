import { env, shouldUseMockOnly } from '../config/env'
import {
  documents,
  knowledgeBases,
  modelConfigs,
  runtimeLogs,
} from '../mockData'
import type {
  ApiRuntimeSnapshot,
  AIApplicationType,
  ChatMessage,
  ChatRequest,
  ChatResponse,
  CreateKnowledgeBaseInput,
  CreateAgentInput,
  CreateModelInput,
  DocumentBusinessMetadata,
  KnowledgeBase,
  KnowledgeParseConfig,
  UpdateKnowledgeBaseInput,
  ConversationAgent,
  KnowledgeDocument,
  KnowledgeChunk,
  LogFilters,
  ModelConfig,
  RetrievalSearchInput,
  RetrievalSearchResult,
  Role,
  RuntimeLog,
} from '../types'

const clone = <T,>(value: T): T => structuredClone(value)
const delay = (ms = 220) => new Promise((resolve) => window.setTimeout(resolve, ms))

let mockKnowledgeBases = clone(knowledgeBases)
let mockDocuments = clone(documents)
let mockModels = clone(modelConfigs)
let mockAgents: ConversationAgent[] = [{
  id: 'agent-demo', name: '企业知识问答助手', description: '用于验证产品资料的知识召回与回答效果',
  systemPrompt: '回答简洁准确，并明确标注引用来源。', knowledgeBaseIds: ['kb-product'],
  recallCount: 20, resultCount: 6, useRerank: true, enabled: true, updatedAt: '刚刚', applicationType: 'knowledge_qa',
}]
type LocalAgentProfile = { applicationType: AIApplicationType; applicationSettings?: Record<string, unknown> }
const readLocalAgentProfiles = (): Record<string, LocalAgentProfile> => {
  if (typeof window === 'undefined') return {}
  try { return JSON.parse(window.localStorage.getItem('kh-agent-profiles') ?? '{}') as Record<string, LocalAgentProfile> } catch { return {} }
}
let localAgentProfiles = readLocalAgentProfiles()
const saveLocalAgentProfile = (id: string, profile: LocalAgentProfile) => {
  localAgentProfiles = { ...localAgentProfiles, [id]: profile }
  window.localStorage.setItem('kh-agent-profiles', JSON.stringify(localAgentProfiles))
}
const storedRole = typeof window === 'undefined' ? null : window.sessionStorage.getItem('kh-role')
let currentRole: Role = storedRole === 'admin' || storedRole === 'manager' || storedRole === 'user' ? storedRole : 'admin'
let knownKnowledgeBaseNames = new Map(mockKnowledgeBases.map((item) => [item.id, item.name]))

let runtimeSnapshot: ApiRuntimeSnapshot = {
  state: shouldUseMockOnly ? 'demo' : 'checking',
  baseUrl: env.apiBaseUrl,
}
const runtimeListeners = new Set<() => void>()
let circuitOpenUntil = 0

function updateRuntime(next: Partial<ApiRuntimeSnapshot>) {
  runtimeSnapshot = { ...runtimeSnapshot, ...next }
  runtimeListeners.forEach((listener) => listener())
}

export const apiRuntime = {
  getSnapshot: () => runtimeSnapshot,
  subscribe: (listener: () => void) => {
    runtimeListeners.add(listener)
    return () => runtimeListeners.delete(listener)
  },
}

class ApiError extends Error {
  status?: number

  constructor(message: string, status?: number) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function endpoint(path: string) {
  return `${env.apiBaseUrl}${path.startsWith('/') ? path : `/${path}`}`
}

async function requestReal<T>(path: string, init: RequestInit = {}, timeoutMs = env.apiTimeoutMs): Promise<T> {
  const controller = new AbortController()
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs)
  const headers = new Headers(init.headers)
  if (init.body && !(init.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json')
  }
  if (!headers.has('X-Role')) headers.set('X-Role', currentRole === 'manager' ? 'knowledge_manager' : currentRole)

  try {
    const response = await fetch(endpoint(path), { ...init, headers, signal: controller.signal })
    if (!response.ok) {
      let detail = `请求失败（HTTP ${response.status}）`
      try {
        const payload = await response.json() as { detail?: string | { message?: string }; message?: string; error?: { message?: string } }
        detail = typeof payload.detail === 'string' ? payload.detail : payload.detail?.message ?? payload.message ?? payload.error?.message ?? detail
      } catch {
        // Keep the HTTP status message when the server did not return JSON.
      }
      throw new ApiError(detail, response.status)
    }
    if (response.status === 204) return undefined as T
    const payload = await response.json() as T | { data: T }
    return (typeof payload === 'object' && payload !== null && 'data' in payload ? payload.data : payload) as T
  } finally {
    window.clearTimeout(timeout)
  }
}

export type EvaluationCaseRecord = { id: string; log_id: string; trace_id: string; query: string; answer: string | null; kind: 'Good Case' | 'Bad Case'; note: string; expected: string; created_at: string; updated_at: string }
export const evaluationCasesApi = {
  list: () => requestReal<EvaluationCaseRecord[]>('/evaluation-cases'),
  save: (data: { log_id: string; kind: 'Good Case' | 'Bad Case'; note: string; expected: string }) => requestReal<EvaluationCaseRecord>('/evaluation-cases', { method: 'PUT', body: JSON.stringify(data) }),
  remove: (id: string) => requestReal<void>(`/evaluation-cases/${encodeURIComponent(id)}`, { method: 'DELETE' }),
}
export type EvaluationRunResult = { case_id: string; query: string; kind: string; expected: string; original_answer: string | null; trace_id: string; status: 'passed' | 'failed' | 'unjudged' | 'error'; answer?: string; error?: string; conversation_id?: string; citations?: Array<{file: string}> }
export type EvaluationRun = { id: string; agent_id: string; agent_name: string; status: string; results: EvaluationRunResult[]; created_at: string }
export const evaluationRunsApi = {
  list: () => requestReal<EvaluationRun[]>('/evaluation-runs'),
  run: (agent_id: string, case_ids: string[]) => requestReal<EvaluationRun>('/evaluation-runs', { method: 'POST', body: JSON.stringify({ agent_id, case_ids }) }, 900_000),
}

export type InsightsData = { days: number; timezone: string; calls: number; anonymous_sessions: number; tokens: number; successes: number; daily: { date: string; count: number }[]; ranking: { id: string; name: string; count: number }[]; gaps: { query: string; count: number }[] }
export const getInsights = (days: number) => requestReal<InsightsData>(`/insights?days=${days}`)
export const getStorageInfo = () => requestReal<{total_bytes:number;used_bytes:number;free_bytes:number}>('/storage-info')
export type RequestLogDetail = { id: string; trace_id: string; query: string; answer: string | null; prompt_tokens: number; completion_tokens: number; total_tokens: number; token_estimated: boolean; error_code: string | null; error_message: string | null; details: { retrieved_count?: number; rerank_fallback?: boolean; rerank_error?: string | null; workflow_executor_code?: string | null; workflow_executor_code_sha256?: string | null; workflow_events?: Array<{node_id:string;node_name:string;type:string;status:string;input?:string;resolved_input?:string;output?:string;error?:string;duration_ms:number;total_tokens?:number}>; trace?: { retrieved: Array<{filename: string; content: string; score: number}>; reranked: Array<{filename: string; content: string; score: number}>; selected: Array<{filename: string; content: string; score: number}>; messages: Array<{role: string; content: string}>; model_output?: string; rerank_requested: boolean; rerank_fallback: boolean; rerank_error?: string | null } | null } }
export const getRequestLogDetail = (id: string) => requestReal<RequestLogDetail>(`/request-logs/${encodeURIComponent(id)}`)
export type ObservationTask = { id: string; task_type: string; status: string; knowledge_base_id: string | null; document_id: string | null; stage: string | null; progress: number; error_message: string | null; payload: Record<string, unknown>; started_at: string | null; finished_at: string | null; created_at: string }
export type ObservationUsage = { id: string; created_at: string; provider: string | null; model_name: string | null; prompt_tokens: number; completion_tokens: number; total_tokens: number; token_estimated: boolean; status: string }
export const observationApi = {
  tasks: () => requestReal<{items: ObservationTask[]; total: number}>('/tasks?limit=200'),
  usage: () => requestReal<{items: ObservationUsage[]; total: number}>('/request-logs?limit=200'),
}
export const knowledgeChunkApi = {
  create: (documentId: string, content: string) => requestReal(`/documents/${encodeURIComponent(documentId)}/chunks`, {method:'POST', body:JSON.stringify({content})}),
  update: (id: string, content: string) => requestReal(`/chunks/${encodeURIComponent(id)}`, {method:'PATCH', body:JSON.stringify({content})}),
  remove: (id: string) => requestReal<void>(`/chunks/${encodeURIComponent(id)}`, {method:'DELETE'}),
}
export type ConversationRecord = { id: string; title: string; agent_id: string | null; updated_at: string }
export const conversationApi = {
  list: (sessionId: string, agentId?: string, publishedVersion?: number) => requestReal<{items: ConversationRecord[]}>(`/conversations?${new URLSearchParams({anonymous_session_id:sessionId, ...(agentId ? {agent_id:agentId} : {}), ...(publishedVersion ? {published_version:String(publishedVersion)} : {draft_only:'true'})})}`),
  create: (sessionId: string, agentId: string | undefined, knowledgeBaseIds: string[], title: string, publishedVersion?: number) => requestReal<ConversationRecord>('/conversations', {method:'POST',body:JSON.stringify({anonymous_session_id:sessionId,agent_id:agentId ?? null,published_version:publishedVersion ?? null,selected_knowledge_base_ids:knowledgeBaseIds,title})}),
}
export type ApplicationVersion = { id: string; agent_id: string; version_number: number; note: string; created_at: string; config: { name: string; description: string; application_type: AIApplicationType | null; system_prompt: string; knowledge_base_ids: string[]; llm_model_config_id: string | null; rerank_model_config_id: string | null; recall_count: number; result_count: number; use_rerank: boolean; workflow?: WorkflowGraph } }
export const applicationVersionsApi = {
  list: (id: string) => requestReal<ApplicationVersion[]>(`/agents/${encodeURIComponent(id)}/versions`),
  publish: (id: string, note: string) => requestReal<ApplicationVersion>(`/agents/${encodeURIComponent(id)}/versions`, {method:'POST',body:JSON.stringify({note})}),
  activate: (id: string, version: number) => requestReal<ApplicationVersion>(`/agents/${encodeURIComponent(id)}/versions/${version}/activate`, {method:'POST'}),
}
export type WorkflowNode = { id: string; type: '流程开始' | '文本拼接' | '指定回复' | '知识库搜索' | 'AI 对话' | '导出文件'; name: string; x: number; y: number; values: Record<string, string | boolean>; summary: string[] }
export type WorkflowGraph = {nodes: WorkflowNode[]; edges: Array<{from:string;to:string}>}
export type WorkflowRun = { id:string; status:string; query:string; output:string|null; published_version:number|null; events:Array<{node_id:string;node_name:string;type:string;status:string;input?:string;resolved_input?:string;system_prompt?:string;output?:string;error?:string;duration_ms:number;total_tokens?:number;file_name?:string;citations?:Array<{file:string;documentId:string}>}>; created_at:string }
export const workflowApi = {
  get: (id:string) => requestReal<{graph:WorkflowGraph|null}>(`/agents/${encodeURIComponent(id)}/workflow`),
  save: (id:string, graph:WorkflowGraph) => requestReal<{graph:WorkflowGraph}>(`/agents/${encodeURIComponent(id)}/workflow`, {method:'PUT',body:JSON.stringify(graph)}),
  run: (id:string, query:string, sessionId?:string, version?:number) => requestReal<WorkflowRun>(`/agents/${encodeURIComponent(id)}/workflow/run`, {method:'POST',body:JSON.stringify({query,use_published:Boolean(sessionId),anonymous_session_id:sessionId,expected_version:version})},300_000),
  runs: (id:string) => requestReal<WorkflowRun[]>(`/agents/${encodeURIComponent(id)}/workflow/runs`),
  sessions: (id:string, sessionId:string, version:number) => requestReal<WorkflowRun[]>(`/agents/${encodeURIComponent(id)}/workflow/sessions?${new URLSearchParams({anonymous_session_id:sessionId,expected_version:String(version)})}`),
  download: async (id:string, runId:string, nodeId:string) => {
    const response = await fetch(endpoint(`/agents/${encodeURIComponent(id)}/workflow/runs/${encodeURIComponent(runId)}/files/${encodeURIComponent(nodeId)}`), {headers:{'X-Role':currentRole === 'manager' ? 'knowledge_manager' : currentRole}})
    if (!response.ok) throw new Error(`文件下载失败（HTTP ${response.status}）`)
    return response.blob()
  },
}

async function request<T>(path: string, init: RequestInit, mock: () => Promise<T> | T): Promise<T> {
  if (shouldUseMockOnly || Date.now() < circuitOpenUntil) {
    await delay()
    return mock()
  }

  try {
    const result = await requestReal<T>(path, init)
    circuitOpenUntil = 0
    updateRuntime({ state: 'online', lastError: undefined, checkedAt: Date.now() })
    return result
  } catch (error) {
    const message = error instanceof Error ? error.message : '无法连接后端服务'
    if (error instanceof ApiError && error.status && error.status < 500) {
      updateRuntime({ state: 'online', lastError: error.status === 404 ? message : undefined, checkedAt: Date.now() })
      if (error.status !== 404 || !env.fallbackToMock) throw error
      await delay(120)
      return mock()
    }
    circuitOpenUntil = Date.now() + 15_000
    updateRuntime({ state: 'offline', lastError: message, checkedAt: Date.now() })
    if (!env.fallbackToMock) throw error
    await delay(120)
    return mock()
  }
}

function listFrom<T>(value: T | T[] | { items: T[] }): T[] {
  if (Array.isArray(value)) return value
  if (typeof value === 'object' && value !== null && 'items' in value && Array.isArray(value.items)) return value.items
  return [value as T]
}

const providerNames: Record<CreateModelInput['provider'], string> = {
  tongyi: '通义百炼',
  openrouter: 'OpenRouter',
  aihubmix: 'AIHubMix',
}

type RawKnowledgeBase = {
  id: string
  name: string
  description?: string
  status?: string
  document_count?: number
  chunk_count?: number
  failed_document_count?: number
  embedding_model_config_id?: string | null
  updated_at?: string
  parse_config?: {
    strategy?: KnowledgeParseConfig['strategy']
    max_chars?: number
    overlap_chars?: number
    table_rows_per_chunk?: number
    include_heading_prefix?: boolean
    regex_pattern?: string
    separators?: string[]
  }
  retrieval_config?: {
    recall_count?: number
    result_count?: number
    use_rerank?: boolean
    context_token_budget?: number
    min_relevance_score?: number
  }
}

type RawBusinessMetadata = {
  time?: string[]
  version?: string
  subjects?: string[]
  owners?: string[]
  keywords?: string[]
  possible_questions?: string[]
  summary?: string
  extraction_method?: string
  model?: string
  extracted_at?: string
}

type RawDocument = {
  id: string
  filename: string
  extension?: string
  size_bytes?: number
  chunk_count?: number
  status?: string
  progress?: number
  error_message?: string | null
  updated_at?: string
  source_metadata?: {
    business_metadata?: RawBusinessMetadata
    chunk_config?: RawAgent['chunk_config']
  }
}

type RawModelConfig = {
  id: string
  display_name: string
  provider: CreateModelInput['provider']
  capability: CreateModelInput['type']
  model_name: string
  status?: string
  is_default?: boolean
}

type RawRequestLog = {
  id: string
  query: string
  knowledge_base_ids?: string[]
  provider?: string | null
  model_name?: string | null
  total_tokens?: number
  total_ms?: number
  status?: string
  retrieval_ms?: number
  rerank_ms?: number
  generation_ms?: number
  created_at?: string
}

type RawMessage = {
  id: string
  role: ChatMessage['role'] | 'system'
  content: string
  citations?: Array<Record<string, unknown>>
  total_tokens?: number
  duration_ms?: number | null
}

type RawAgent = {
  id: string
  name: string
  description?: string
  system_prompt?: string
  application_type?: AIApplicationType | null
  application_settings?: Record<string, unknown> | null
  published_version?: number | null
  knowledge_base_ids?: string[]
  llm_model_config_id?: string | null
  rerank_model_config_id?: string | null
  recall_count?: number
  result_count?: number
  use_rerank?: boolean
  enabled?: boolean
  updated_at?: string
  chunk_config?: { strategy?: KnowledgeParseConfig['strategy']; max_chars?: number; overlap_chars?: number; table_rows_per_chunk?: number; include_heading_prefix?: boolean; regex_pattern?: string; separators?: string[] } | null
}

function agentChunkPayload(config?: KnowledgeParseConfig) {
  return config ? { strategy: config.strategy, max_chars: config.maxChars, overlap_chars: config.overlapChars, table_rows_per_chunk: config.tableRowsPerChunk, include_heading_prefix: config.includeHeadingPrefix, regex_pattern: config.regexPattern, separators: config.separators } : undefined
}

function displayDate(value?: string) {
  if (!value) return '刚刚'
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
}

function displaySize(bytes = 0) {
  if (!bytes) return '—'
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function mapKnowledgeBase(item: KnowledgeBase | RawKnowledgeBase): KnowledgeBase {
  if ('documentCount' in item) return item
  const palette = ['#635bff', '#0f9f7a', '#f59e0b', '#2980f0', '#64748b']
  return {
    id: item.id,
    name: item.name,
    description: item.description ?? '',
    documentCount: item.document_count ?? 0,
    chunkCount: item.chunk_count ?? 0,
    failedDocumentCount: item.failed_document_count ?? 0,
    embeddingModelConfigId: item.embedding_model_config_id,
    status: item.status === 'active' || item.status === 'healthy' ? 'healthy' : 'updating',
    updatedAt: displayDate(item.updated_at),
    color: palette[Math.abs(item.name.length + item.id.length) % palette.length],
    icon: item.name.slice(0, 1),
    parseConfig: {
      strategy: item.parse_config?.strategy ?? 'smart',
      maxChars: item.parse_config?.max_chars ?? 1200,
      overlapChars: item.parse_config?.overlap_chars ?? 120,
      tableRowsPerChunk: item.parse_config?.table_rows_per_chunk ?? 20,
      includeHeadingPrefix: item.parse_config?.include_heading_prefix ?? true,
      regexPattern: item.parse_config?.regex_pattern ?? '\\n{2,}',
      separators: item.parse_config?.separators ?? ['。', '！', '？', '\n'],
    },
    retrievalConfig: {
      recallCount: item.retrieval_config?.recall_count ?? 20,
      resultCount: item.retrieval_config?.result_count ?? 6,
      useRerank: item.retrieval_config?.use_rerank ?? true,
      contextTokenBudget: item.retrieval_config?.context_token_budget ?? 4000,
      minRelevanceScore: item.retrieval_config?.min_relevance_score ?? 0,
    },
  }
}

function mapDocument(item: KnowledgeDocument | RawDocument): KnowledgeDocument {
  if ('name' in item) return item
  const extension = (item.extension ?? item.filename.split('.').pop() ?? '').toLowerCase()
  const type = extension === 'pdf' ? 'PDF' : extension === 'docx' ? 'Word' : extension === 'xlsx' ? 'Excel' : extension === 'csv' ? 'CSV' : extension === 'md' ? 'Markdown' : /^(png|jpe?g|webp)$/.test(extension) ? '图片' : extension.toUpperCase() || '文件'
  return {
    id: item.id,
    name: item.filename,
    type,
    size: displaySize(item.size_bytes),
    chunks: item.chunk_count ?? 0,
    status: item.status === 'ready' ? 'ready' : item.status === 'failed' ? 'failed' : 'processing',
    progress: item.progress ?? 0,
    errorMessage: item.error_message ?? undefined,
    updatedAt: displayDate(item.updated_at),
    metadata: mapBusinessMetadata(item.source_metadata?.business_metadata),
    chunkConfig: item.source_metadata?.chunk_config ? { strategy: item.source_metadata.chunk_config.strategy ?? 'smart', maxChars: item.source_metadata.chunk_config.max_chars ?? 1200, overlapChars: item.source_metadata.chunk_config.overlap_chars ?? 120, tableRowsPerChunk: item.source_metadata.chunk_config.table_rows_per_chunk ?? 20, includeHeadingPrefix: item.source_metadata.chunk_config.include_heading_prefix ?? true, regexPattern: item.source_metadata.chunk_config.regex_pattern ?? '\\n{2,}', separators: item.source_metadata.chunk_config.separators ?? ['。', '！', '？', '\n'] } : undefined,
  }
}

function mapBusinessMetadata(raw?: RawBusinessMetadata): DocumentBusinessMetadata {
  return {
    time: raw?.time ?? [],
    version: raw?.version ?? '',
    subjects: raw?.subjects ?? [],
    owners: raw?.owners ?? [],
    keywords: raw?.keywords ?? [],
    possibleQuestions: raw?.possible_questions ?? [],
    summary: raw?.summary ?? '',
    extractionMethod: raw?.extraction_method,
    model: raw?.model,
    extractedAt: raw?.extracted_at,
  }
}

function mapModel(item: ModelConfig | RawModelConfig): ModelConfig {
  if ('key' in item) return item
  return {
    key: item.id,
    name: item.display_name,
    provider: providerNames[item.provider] ?? item.provider,
    type: item.capability === 'llm' ? 'LLM' : item.capability === 'embedding' ? 'Embedding' : item.capability === 'rerank' ? 'Rerank' : 'OCR',
    modelId: item.model_name,
    status: item.status === 'available' || item.status === 'connected' ? 'connected' : 'untested',
    isDefault: item.is_default ?? false,
  }
}

function mapRequestLog(item: RuntimeLog | RawRequestLog): RuntimeLog {
  if ('knowledgeBase' in item) return item
  return {
    id: item.id,
    query: item.query,
    knowledgeBase: item.knowledge_base_ids?.map((id) => knownKnowledgeBaseNames.get(id) ?? id).join('、') || '未指定',
    model: item.model_name ?? item.provider ?? '—',
    tokens: item.total_tokens ?? 0,
    duration: (item.total_ms ?? 0) / 1000,
    status: item.status === 'success' ? 'success' : 'failed',
    time: item.created_at ? new Date(item.created_at).toLocaleTimeString('zh-CN', { hour12: false }) : '—',
    retrievalMs: item.retrieval_ms ?? 0,
    rerankMs: item.rerank_ms ?? 0,
    generationMs: item.generation_ms ?? 0,
  }
}

function mapMessage(item: ChatMessage | RawMessage): ChatMessage | null {
  if (item.role === 'system') return null
  if ('meta' in item) return item
  const raw = item as RawMessage
  const mappedCitations = raw.citations?.map((citation, index) => {
    const source = citation as Record<string, unknown>
    return {
      id: index + 1,
      file: String(source.file_name ?? source.file ?? '来源文件'),
      knowledgeBase: String(source.knowledge_base ?? source.knowledgeBase ?? '企业知识库'),
      score: Number(source.score ?? 0),
      excerpt: String(source.snippet ?? source.excerpt ?? ''),
      type: String(source.type ?? '文件'),
      documentId: source.documentId ? String(source.documentId) : source.document_id ? String(source.document_id) : undefined,
      chunkId: source.chunkId ? String(source.chunkId) : source.chunk_id ? String(source.chunk_id) : undefined,
    }
  })
  return {
    id: item.id,
    role: item.role,
    content: item.content,
    citations: mappedCitations,
    meta: raw.duration_ms || raw.total_tokens ? `用时 ${((raw.duration_ms ?? 0) / 1000).toFixed(1)} 秒 · ${(raw.total_tokens ?? 0).toLocaleString()} Tokens` : undefined,
  }
}

function mapAgent(item: ConversationAgent | RawAgent): ConversationAgent {
  if ('systemPrompt' in item) return item
  const localProfile = localAgentProfiles[item.id]
  return {
    id: item.id,
    name: item.name,
    description: item.description ?? '',
    systemPrompt: item.system_prompt ?? '',
    knowledgeBaseIds: item.knowledge_base_ids ?? [],
    llmModelConfigId: item.llm_model_config_id ?? undefined,
    rerankModelConfigId: item.rerank_model_config_id ?? undefined,
    recallCount: item.recall_count ?? 20,
    resultCount: item.result_count ?? 6,
    useRerank: item.use_rerank ?? true,
    enabled: item.enabled ?? true,
    updatedAt: displayDate(item.updated_at),
    applicationType: item.application_type ?? localProfile?.applicationType ?? 'knowledge_qa',
    applicationSettings: item.application_type ? item.application_settings ?? undefined : localProfile?.applicationSettings,
    publishedVersion: item.published_version,
    chunkConfig: item.chunk_config ? { strategy: item.chunk_config.strategy ?? 'smart', maxChars: item.chunk_config.max_chars ?? 1200, overlapChars: item.chunk_config.overlap_chars ?? 120, tableRowsPerChunk: item.chunk_config.table_rows_per_chunk ?? 20, includeHeadingPrefix: item.chunk_config.include_heading_prefix ?? true, regexPattern: item.chunk_config.regex_pattern ?? '\\n{2,}', separators: item.chunk_config.separators ?? ['。', '！', '？', '\n'] } : undefined,
  }
}

export const api = {
  getRole(): Role {
    return currentRole
  },

  setRole(role: Role) {
    currentRole = role
    window.sessionStorage.setItem('kh-role', role)
  },

  documentContentUrl(documentId: string) {
    return endpoint(`/documents/${encodeURIComponent(documentId)}/content`)
  },

  async checkHealth(): Promise<ApiRuntimeSnapshot> {
    if (shouldUseMockOnly) {
      updateRuntime({ state: 'demo', checkedAt: Date.now(), lastError: undefined })
      return apiRuntime.getSnapshot()
    }
    updateRuntime({ state: 'checking' })
    try {
      await requestReal<unknown>('/health')
      circuitOpenUntil = 0
      updateRuntime({ state: 'online', checkedAt: Date.now(), lastError: undefined })
    } catch (error) {
      const message = error instanceof Error ? error.message : '无法连接后端服务'
      circuitOpenUntil = Date.now() + 15_000
      updateRuntime({ state: 'offline', checkedAt: Date.now(), lastError: message })
    }
    return apiRuntime.getSnapshot()
  },

  async getKnowledgeBases(): Promise<KnowledgeBase[]> {
    const result = await request<Array<KnowledgeBase | RawKnowledgeBase> | { items: Array<KnowledgeBase | RawKnowledgeBase> }>('/knowledge-bases', {}, () => clone(mockKnowledgeBases))
    const mapped = listFrom(result).map(mapKnowledgeBase)
    knownKnowledgeBaseNames = new Map(mapped.map((item) => [item.id, item.name]))
    return mapped
  },

  async getAgents(): Promise<ConversationAgent[]> {
    const result = await request<Array<ConversationAgent | RawAgent> | { items: Array<ConversationAgent | RawAgent> }>('/agents', {}, () => clone(mockAgents))
    return listFrom(result).map(mapAgent)
  },

  async createAgent(input: CreateAgentInput): Promise<ConversationAgent> {
    const payload = {
      name: input.name,
      description: input.description ?? '',
      system_prompt: input.systemPrompt ?? '',
      application_type: input.applicationType ?? 'knowledge_qa',
      application_settings: input.applicationSettings ?? {},
      knowledge_base_ids: input.knowledgeBaseIds,
      llm_model_config_id: input.llmModelConfigId ?? null,
      rerank_model_config_id: input.rerankModelConfigId ?? null,
      recall_count: input.recallCount,
      result_count: input.resultCount,
      use_rerank: input.useRerank,
      chunk_config: agentChunkPayload(input.chunkConfig),
    }
    const mockCreate = () => {
      const created: ConversationAgent = { id: `agent-${Date.now()}`, enabled: true, updatedAt: '刚刚', ...input, description: input.description ?? '', systemPrompt: input.systemPrompt ?? '', applicationType: input.applicationType ?? 'knowledge_qa' }
      mockAgents = [created, ...mockAgents]
      return clone(created)
    }
    const result = shouldUseMockOnly ? mockCreate() : await requestReal<ConversationAgent | RawAgent>('/agents', { method: 'POST', body: JSON.stringify(payload) }, 300_000)
    const mapped = mapAgent(result)
    if (shouldUseMockOnly) saveLocalAgentProfile(mapped.id, { applicationType: mapped.applicationType, applicationSettings: mapped.applicationSettings })
    return mapped
  },

  async updateAgent(agentId: string, input: CreateAgentInput): Promise<ConversationAgent> {
    const payload = { name: input.name, description: input.description ?? '', system_prompt: input.systemPrompt ?? '', application_type: input.applicationType ?? 'knowledge_qa', application_settings: input.applicationSettings ?? {}, knowledge_base_ids: input.knowledgeBaseIds, llm_model_config_id: input.llmModelConfigId ?? null, rerank_model_config_id: input.rerankModelConfigId ?? null, recall_count: input.recallCount, result_count: input.resultCount, use_rerank: input.useRerank, chunk_config: agentChunkPayload(input.chunkConfig) }
    const mockUpdate = () => {
      mockAgents = mockAgents.map((item) => item.id === agentId ? { ...item, ...input, applicationType: input.applicationType ?? item.applicationType, description: input.description ?? '', systemPrompt: input.systemPrompt ?? '', updatedAt: '刚刚' } : item)
      return clone(mockAgents.find((item) => item.id === agentId)!)
    }
    const result = shouldUseMockOnly ? mockUpdate() : await requestReal<ConversationAgent | RawAgent>(`/agents/${encodeURIComponent(agentId)}`, { method: 'PATCH', body: JSON.stringify(payload) }, 300_000)
    const mapped = mapAgent(result)
    if (shouldUseMockOnly) saveLocalAgentProfile(mapped.id, { applicationType: mapped.applicationType, applicationSettings: mapped.applicationSettings })
    return mapped
  },

  async createKnowledgeBase(input: CreateKnowledgeBaseInput): Promise<KnowledgeBase> {
    const result = await request<KnowledgeBase | RawKnowledgeBase>('/knowledge-bases', { method: 'POST', body: JSON.stringify({ name: input.name, description: input.description ?? '', embedding_model_config_id: input.embeddingModel || null }) }, () => {
      const item: KnowledgeBase = {
        id: `kb-${Date.now()}`,
        name: input.name,
        description: input.description || '暂未填写知识库说明',
        documentCount: 0,
        chunkCount: 0,
        status: 'healthy',
        updatedAt: '刚刚',
        color: '#635bff',
        icon: input.name.slice(0, 1),
      }
      mockKnowledgeBases = [item, ...mockKnowledgeBases]
      return clone(item)
    })
    return mapKnowledgeBase(result)
  },

  async updateKnowledgeBase(knowledgeBaseId: string, input: UpdateKnowledgeBaseInput): Promise<KnowledgeBase> {
    const payload = {
      name: input.name,
      description: input.description,
      parse_config: {
        strategy: input.parseConfig.strategy,
        max_chars: input.parseConfig.maxChars,
        overlap_chars: input.parseConfig.overlapChars,
        table_rows_per_chunk: input.parseConfig.tableRowsPerChunk,
        include_heading_prefix: input.parseConfig.includeHeadingPrefix,
        regex_pattern: input.parseConfig.regexPattern,
        separators: input.parseConfig.separators,
      },
      retrieval_config: {
        recall_count: input.retrievalConfig.recallCount,
        result_count: input.retrievalConfig.resultCount,
        use_rerank: input.retrievalConfig.useRerank,
        context_token_budget: input.retrievalConfig.contextTokenBudget,
        min_relevance_score: input.retrievalConfig.minRelevanceScore,
      },
    }
    const result = await request<KnowledgeBase | RawKnowledgeBase>(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}`, { method: 'PATCH', body: JSON.stringify(payload) }, () => {
      const current = mockKnowledgeBases.find((item) => item.id === knowledgeBaseId)
      if (!current) throw new ApiError('知识库不存在', 404)
      const updated = { ...current, ...input, updatedAt: '刚刚' }
      mockKnowledgeBases = mockKnowledgeBases.map((item) => item.id === knowledgeBaseId ? updated : item)
      return clone(updated)
    })
    return mapKnowledgeBase(result)
  },

  async rebuildKnowledgeBase(knowledgeBaseId: string): Promise<KnowledgeDocument[]> {
    const result = await request<Array<KnowledgeDocument | RawDocument>>(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/documents/rebuild`, { method: 'POST' }, async () => {
      await delay(900)
      mockDocuments = mockDocuments.map((item) => ({ ...item, updatedAt: '刚刚' }))
      return clone(mockDocuments)
    })
    return listFrom(result).map(mapDocument)
  },

  async getDocuments(knowledgeBaseId: string): Promise<KnowledgeDocument[]> {
    const result = await request<Array<KnowledgeDocument | RawDocument> | { items: Array<KnowledgeDocument | RawDocument> }>(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/documents`, {}, () => clone(mockDocuments))
    return listFrom(result).map(mapDocument)
  },

  async getKnowledgeChunks(knowledgeBaseId: string, query = ''): Promise<{ items: KnowledgeChunk[]; total: number }> {
    if (shouldUseMockOnly) return { items: [], total: 0 }
    const params = new URLSearchParams({ limit: '100' })
    if (query) params.set('q', query)
    const result = await requestReal<{ items: Array<{ id: string; document_id: string; ordinal: number; content: string; content_type: string; token_count: number }>; total: number }>(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/chunks?${params}`)
    return { total: result.total, items: result.items.map((item) => ({ id: item.id, documentId: item.document_id, ordinal: item.ordinal, content: item.content, contentType: item.content_type, tokenCount: item.token_count })) }
  },

  async getDocumentChunks(documentId: string, offset = 0): Promise<{ items: KnowledgeChunk[]; total: number }> {
    if (shouldUseMockOnly) return { items: [], total: 0 }
    const result = await requestReal<{ items: Array<{ id: string; document_id: string; ordinal: number; content: string; content_type: string; token_count: number }>; total: number }>(`/documents/${encodeURIComponent(documentId)}/chunks?limit=100&offset=${offset}`)
    return { total: result.total, items: result.items.map((item) => ({ id: item.id, documentId: item.document_id, ordinal: item.ordinal, content: item.content, contentType: item.content_type, tokenCount: item.token_count })) }
  },

  async importDocuments(knowledgeBaseId: string, files: File[], configs?: KnowledgeParseConfig[]): Promise<KnowledgeDocument[]> {
    const body = new FormData()
    files.forEach((file) => body.append('files', file))
    if (configs) body.append('chunk_configs', JSON.stringify(configs.map((config) => agentChunkPayload(config))))
    const mockImport = () => {
      const names = files.length ? files.map((file) => file.name) : ['新员工入职指南.pdf', '服务流程图.png']
      const batchId = Date.now()
      const incoming: KnowledgeDocument[] = names.map((name, index) => ({
        id: `new-${batchId}-${index}`,
        name,
        type: /\.(png|jpe?g|webp)$/i.test(name) ? '图片' : /\.xlsx$/i.test(name) ? 'Excel' : /\.csv$/i.test(name) ? 'CSV' : /\.docx$/i.test(name) ? 'Word' : /\.md$/i.test(name) ? 'Markdown' : 'PDF',
        size: files[index]?.size ? `${Math.max(files[index].size / 1024 / 1024, 0.01).toFixed(1)} MB` : index === 0 ? '1.8 MB' : '2.6 MB',
        chunks: 0,
        status: 'processing',
        progress: 12,
        updatedAt: '刚刚',
        metadata: {
          time: ['2026年'], version: 'V1.0', subjects: ['企业员工'], owners: ['知识管理部'],
          keywords: ['企业知识库', '使用指南', '流程'], possibleQuestions: [`${name}主要讲了什么？`],
          summary: '系统已自动抽取文档摘要与可检索元数据。', extractionMethod: 'rules',
        },
      }))
      mockDocuments = [...incoming, ...mockDocuments]
      window.setTimeout(() => {
        mockDocuments = mockDocuments.map((item) => incoming.some((entry) => entry.id === item.id)
          ? { ...item, status: 'ready', progress: 100, chunks: 32 + Math.round(Math.random() * 18) }
          : item)
      }, 1_800)
      return clone(incoming)
    }
    const result = shouldUseMockOnly ? mockImport() : await requestReal<Array<KnowledgeDocument | RawDocument> | { items: Array<KnowledgeDocument | RawDocument> }>(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/documents`, { method: 'POST', body }, 300_000)
    return listFrom(result).map(mapDocument)
  },

  async previewDocumentChunks(knowledgeBaseId: string, file: File, config: KnowledgeParseConfig): Promise<{ filename: string; total: number; average_chars: number; max_chars: number; warnings: string[]; items: Array<{ content: string; token_count: number; heading_path: string[]; parent_content?: string | null }> }> {
    if (shouldUseMockOnly) throw new Error('切块预览需要连接后端。')
    const body = new FormData()
    body.append('file', file)
    body.append('chunk_config', JSON.stringify(agentChunkPayload(config)))
    return requestReal(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/documents/preview`, { method: 'POST', body }, 300_000)
  },

  async retryDocument(knowledgeBaseId: string, documentId: string): Promise<KnowledgeDocument> {
    return request(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/documents/${encodeURIComponent(documentId)}/retry`, { method: 'POST' }, () => {
      const current = mockDocuments.find((item) => item.id === documentId)
      const processing: KnowledgeDocument = current
        ? { ...current, status: 'processing', progress: 24, updatedAt: '处理中' }
        : { id: documentId, name: '待处理文档', type: 'PDF', size: '—', chunks: 0, status: 'processing', progress: 24, updatedAt: '处理中', metadata: { time: [], version: '', subjects: [], owners: [], keywords: [], possibleQuestions: [], summary: '' } }
      mockDocuments = mockDocuments.map((item) => item.id === documentId ? processing : item)
      window.setTimeout(() => {
        mockDocuments = mockDocuments.map((item) => item.id === documentId ? { ...item, status: 'ready', progress: 100, chunks: 18, updatedAt: '刚刚' } : item)
      }, 1_200)
      return clone(processing)
    })
  },

  async updateDocumentChunkConfig(documentId: string, config: KnowledgeParseConfig): Promise<KnowledgeDocument> {
    const result = await requestReal<RawDocument>(`/documents/${encodeURIComponent(documentId)}/chunk-config`, { method: 'PUT', body: JSON.stringify({ chunk_config: agentChunkPayload(config) }) }, 300_000)
    return mapDocument(result)
  },

  async updateDocumentMetadata(documentId: string, metadata: DocumentBusinessMetadata): Promise<KnowledgeDocument> {
    const payload = {
      time: metadata.time,
      version: metadata.version,
      subjects: metadata.subjects,
      owners: metadata.owners,
      keywords: metadata.keywords,
      possible_questions: metadata.possibleQuestions,
      summary: metadata.summary,
    }
    const result = await request<KnowledgeDocument | RawDocument>(`/documents/${encodeURIComponent(documentId)}/metadata`, { method: 'PATCH', body: JSON.stringify(payload) }, () => {
      const updated = mockDocuments.find((item) => item.id === documentId)
      if (!updated) throw new ApiError('文档不存在', 404)
      const next = { ...updated, metadata: { ...metadata, extractionMethod: 'manual', extractedAt: new Date().toISOString() }, updatedAt: '刚刚' }
      mockDocuments = mockDocuments.map((item) => item.id === documentId ? next : item)
      return clone(next)
    })
    return mapDocument(result)
  },

  async searchKnowledgeBase(knowledgeBaseId: string, input: RetrievalSearchInput): Promise<RetrievalSearchResult> {
    if (shouldUseMockOnly) throw new Error('检索测试需要连接后端。')
    return requestReal(`/knowledge-bases/${encodeURIComponent(knowledgeBaseId)}/search`, { method: 'POST', body: JSON.stringify(input) }, 300_000)
  },

  async getChatHistory(conversationId = 'demo'): Promise<ChatMessage[]> {
    const result = await requestReal<Array<ChatMessage | RawMessage> | { items: Array<ChatMessage | RawMessage> }>(`/conversations/${encodeURIComponent(conversationId)}/messages`)
    return listFrom(result).map(mapMessage).filter((item): item is ChatMessage => Boolean(item))
  },

  async sendChatMessage(input: ChatRequest): Promise<ChatResponse> {
    return requestReal('/chat', { method: 'POST', body: JSON.stringify(input) }, 300_000)
  },

  async getModels(): Promise<ModelConfig[]> {
    const result = await request<Array<ModelConfig | RawModelConfig> | { items: Array<ModelConfig | RawModelConfig> }>('/model-configs', {}, () => clone(mockModels))
    return listFrom(result).map(mapModel)
  },

  async createModel(input: CreateModelInput): Promise<ModelConfig> {
    const payload = {
      display_name: input.name,
      provider: input.provider,
      capability: input.type,
      model_name: input.modelId,
      base_url: input.baseUrl || null,
      api_key: input.apiKey,
      is_default: false,
    }
    const result = await request<ModelConfig | RawModelConfig>('/model-configs', { method: 'POST', body: JSON.stringify(payload) }, () => {
      const item: ModelConfig = {
        key: String(Date.now()),
        name: input.name,
        provider: providerNames[input.provider],
        type: input.type === 'llm' ? 'LLM' : input.type === 'embedding' ? 'Embedding' : input.type === 'rerank' ? 'Rerank' : 'OCR',
        modelId: input.modelId,
        status: 'untested',
        isDefault: false,
      }
      mockModels = [...mockModels, item]
      return clone(item)
    })
    return mapModel(result)
  },

  async testModel(modelId: string): Promise<ModelConfig> {
    const result = await request<ModelConfig | RawModelConfig>(`/model-configs/${encodeURIComponent(modelId)}/test`, { method: 'POST' }, async () => {
      await delay(600)
      mockModels = mockModels.map((item) => item.key === modelId ? { ...item, status: 'connected' } : item)
      return clone(mockModels.find((item) => item.key === modelId)!)
    })
    return mapModel(result)
  },

  async getLogs(filters: LogFilters = {}): Promise<RuntimeLog[]> {
    const params = new URLSearchParams()
    if (filters.query) params.set('q', filters.query)
    if (filters.status && filters.status !== 'all') params.set('status', filters.status)
    if (filters.knowledgeBaseId && filters.knowledgeBaseId !== 'all') params.set('knowledge_base_id', filters.knowledgeBaseId)
    const suffix = params.size ? `?${params.toString()}` : ''
    const result = await request<Array<RuntimeLog | RawRequestLog> | { items: Array<RuntimeLog | RawRequestLog> }>(`/request-logs${suffix}`, {}, () => runtimeLogs.filter((item) => {
      const matchesQuery = !filters.query || item.query.includes(filters.query) || item.id.toLowerCase().includes(filters.query.toLowerCase())
      const matchesStatus = !filters.status || filters.status === 'all' || item.status === filters.status
      const selectedKnowledgeBase = mockKnowledgeBases.find((entry) => entry.id === filters.knowledgeBaseId)
      const matchesKnowledgeBase = !filters.knowledgeBaseId || filters.knowledgeBaseId === 'all' || item.knowledgeBase === selectedKnowledgeBase?.name
      return matchesQuery && matchesStatus && matchesKnowledgeBase
    }))
    return listFrom(result).map(mapRequestLog)
  },
}

export { ApiError }
