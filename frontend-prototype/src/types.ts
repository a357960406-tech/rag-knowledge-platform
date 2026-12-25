export type Role = 'admin' | 'manager' | 'user'

export type PageKey = 'overview' | 'agents' | 'chat' | 'knowledge' | 'models' | 'logs' | 'tools' | 'insights' | 'access-demo'

export type DocumentStatus = 'ready' | 'processing' | 'failed'

export interface KnowledgeBase {
  id: string
  name: string
  description: string
  documentCount: number
  chunkCount: number
  failedDocumentCount?: number
  status: 'healthy' | 'updating'
  updatedAt: string
  color: string
  icon: string
  embeddingModelConfigId?: string | null
  parseConfig?: KnowledgeParseConfig
  retrievalConfig?: KnowledgeRetrievalConfig
}

export interface KnowledgeParseConfig {
  strategy: ChunkStrategy
  maxChars: number
  overlapChars: number
  tableRowsPerChunk: number
  includeHeadingPrefix: boolean
  regexPattern: string
  separators: string[]
}

export type ChunkStrategy = 'smart' | 'length' | 'page' | 'heading' | 'regex' | 'separator' | 'table_rows' | 'parent_child'

export interface KnowledgeRetrievalConfig {
  recallCount: number
  resultCount: number
  useRerank: boolean
  contextTokenBudget: number
  minRelevanceScore: number
}

export interface UpdateKnowledgeBaseInput {
  name: string
  description: string
  parseConfig: KnowledgeParseConfig
  retrievalConfig: KnowledgeRetrievalConfig
}

export interface KnowledgeDocument {
  id: string
  name: string
  type: string
  size: string
  chunks: number
  status: DocumentStatus
  progress?: number
  errorMessage?: string
  updatedAt: string
  metadata?: DocumentBusinessMetadata
  chunkConfig?: KnowledgeParseConfig
}

export interface KnowledgeChunk {
  id: string
  documentId: string
  ordinal: number
  content: string
  contentType: string
  tokenCount: number
}

export interface DocumentBusinessMetadata {
  time: string[]
  version: string
  subjects: string[]
  owners: string[]
  keywords: string[]
  possibleQuestions: string[]
  summary: string
  extractionMethod?: 'llm' | 'rules' | 'manual' | string
  model?: string
  extractedAt?: string
}

export interface Citation {
  id: number
  file: string
  knowledgeBase: string
  score: number
  excerpt: string
  type: string
  documentId?: string
  chunkId?: string
}

export interface ChatMessage {
  id: string
  role: 'assistant' | 'user'
  content: string
  citations?: Citation[]
  meta?: string
}

export interface RuntimeLog {
  id: string
  query: string
  knowledgeBase: string
  model: string
  tokens: number
  duration: number
  status: 'success' | 'failed'
  time: string
  retrievalMs: number
  rerankMs: number
  generationMs: number
}

export type ModelType = 'LLM' | 'Embedding' | 'Rerank' | 'OCR'

export interface ModelConfig {
  key: string
  name: string
  provider: string
  type: ModelType
  modelId: string
  status: 'connected' | 'untested'
  isDefault: boolean
}

export interface CreateKnowledgeBaseInput {
  name: string
  description?: string
  embeddingModel?: string
}

export interface CreateModelInput {
  name: string
  provider: 'tongyi' | 'openrouter' | 'aihubmix'
  type: Lowercase<ModelType>
  modelId: string
  baseUrl?: string
  apiKey: string
}

export interface RetrievalSearchInput {
  query: string
  recallCount: number
  resultCount: number
  rerank: boolean
}

export interface RetrievalSearchResult {
  items: Citation[]
  recalled: number
  retrievalMs: number
  keywordMs: number
  rerankMs: number
  totalMs: number
}

export interface ChatRequest {
  agentId?: string
  usePublished?: boolean
  conversationId?: string
  query: string
  knowledgeBaseIds: string[]
}

export interface ConversationAgent {
  id: string
  name: string
  description: string
  systemPrompt: string
  knowledgeBaseIds: string[]
  llmModelConfigId?: string
  rerankModelConfigId?: string
  recallCount: number
  resultCount: number
  useRerank: boolean
  enabled: boolean
  updatedAt: string
  applicationType: AIApplicationType
  applicationSettings?: Record<string, unknown>
  publishedVersion?: number | null
  chunkConfig?: KnowledgeParseConfig
}

export type AIApplicationType = 'knowledge_qa' | 'customer_service' | 'report_writer' | 'copywriter'

export interface CreateAgentInput {
  name: string
  description?: string
  systemPrompt?: string
  knowledgeBaseIds: string[]
  llmModelConfigId?: string
  rerankModelConfigId?: string
  recallCount: number
  resultCount: number
  useRerank: boolean
  applicationType?: AIApplicationType
  applicationSettings?: Record<string, unknown>
  chunkConfig?: KnowledgeParseConfig
}

export interface ChatResponse {
  message: ChatMessage
  conversationId: string
}

export interface LogFilters {
  query?: string
  status?: RuntimeLog['status'] | 'all'
  knowledgeBaseId?: string
}

export type ApiRuntimeState = 'demo' | 'checking' | 'online' | 'offline'

export interface ApiRuntimeSnapshot {
  state: ApiRuntimeState
  baseUrl: string
  lastError?: string
  checkedAt?: number
}
