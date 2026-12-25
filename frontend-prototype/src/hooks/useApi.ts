import { useSyncExternalStore } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, apiRuntime, getStorageInfo } from '../services/api'
import { knowledgeBases, modelConfigs } from '../mockData'
import type {
  ChatRequest,
  CreateAgentInput,
  CreateKnowledgeBaseInput,
  CreateModelInput,
  DocumentBusinessMetadata,
  KnowledgeDocument,
  KnowledgeParseConfig,
  LogFilters,
  RetrievalSearchInput,
  UpdateKnowledgeBaseInput,
} from '../types'

export const queryKeys = {
  health: ['api-health'] as const,
  knowledgeBases: ['knowledge-bases'] as const,
  documents: (knowledgeBaseId: string) => ['knowledge-bases', knowledgeBaseId, 'documents'] as const,
  chat: (conversationId: string) => ['conversations', conversationId, 'messages'] as const,
  models: ['models'] as const,
  logs: (filters: LogFilters) => ['runtime-logs', filters] as const,
  agents: ['conversation-agents'] as const,
}

export function useApiRuntime() {
  const snapshot = useSyncExternalStore(apiRuntime.subscribe, apiRuntime.getSnapshot, apiRuntime.getSnapshot)
  useQuery({
    queryKey: queryKeys.health,
    queryFn: api.checkHealth,
    staleTime: 15_000,
    refetchInterval: 30_000,
    retry: false,
  })
  return snapshot
}

export function useKnowledgeBases() {
  return useQuery({
    queryKey: queryKeys.knowledgeBases,
    queryFn: api.getKnowledgeBases,
  })
}

export function useAgents() {
  return useQuery({ queryKey: queryKeys.agents, queryFn: api.getAgents })
}

export function useStorageInfo(enabled: boolean) {
  return useQuery({queryKey:['storage-info'],queryFn:getStorageInfo,enabled,refetchInterval:60_000,retry:false})
}

export function useCreateAgent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: CreateAgentInput) => api.createAgent(input),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: queryKeys.agents }),
  })
}

export function useUpdateAgent() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ agentId, input }: { agentId: string; input: CreateAgentInput }) => api.updateAgent(agentId, input),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: queryKeys.agents }),
  })
}

export function useCreateKnowledgeBase() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: CreateKnowledgeBaseInput) => api.createKnowledgeBase(input),
    onSuccess: (created) => {
      queryClient.setQueryData(queryKeys.knowledgeBases, (current: typeof knowledgeBases | undefined) => current ? [created, ...current] : [created])
      void queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases })
    },
  })
}

export function useUpdateKnowledgeBase() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ knowledgeBaseId, input }: { knowledgeBaseId: string; input: UpdateKnowledgeBaseInput }) => api.updateKnowledgeBase(knowledgeBaseId, input),
    onSuccess: (updated) => queryClient.setQueryData(
      queryKeys.knowledgeBases,
      (current: typeof knowledgeBases | undefined) => current?.map((item) => item.id === updated.id ? updated : item),
    ),
  })
}

export function useRebuildKnowledgeBase(knowledgeBaseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => api.rebuildKnowledgeBase(knowledgeBaseId),
    onSuccess: (documents) => {
      queryClient.setQueryData(queryKeys.documents(knowledgeBaseId), documents)
      void queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases })
    },
  })
}

export function useKnowledgeDocuments(knowledgeBaseId: string) {
  return useQuery({
    queryKey: queryKeys.documents(knowledgeBaseId),
    queryFn: () => api.getDocuments(knowledgeBaseId),
    enabled: Boolean(knowledgeBaseId),
    refetchInterval: (query) => query.state.data?.some((item) => item.status === 'processing') ? 2_000 : false,
  })
}

export function useKnowledgeChunks(knowledgeBaseId: string, query: string, enabled: boolean) {
  return useQuery({ queryKey: ['knowledge-chunks', knowledgeBaseId, query], queryFn: () => api.getKnowledgeChunks(knowledgeBaseId, query), enabled: Boolean(knowledgeBaseId) && enabled })
}

export function useDocumentChunks(documentId: string | undefined, offset: number) {
  return useQuery({ queryKey: ['document-chunks', documentId, offset], queryFn: () => api.getDocumentChunks(documentId!, offset), enabled: Boolean(documentId) })
}

export function useImportDocuments(knowledgeBaseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: { files: File[]; configs?: KnowledgeParseConfig[] }) => api.importDocuments(knowledgeBaseId, input.files, input.configs),
    onSuccess: (incoming) => {
      queryClient.setQueryData<KnowledgeDocument[]>(queryKeys.documents(knowledgeBaseId), (current = []) => [
        ...incoming,
        ...current.filter((item) => !incoming.some((entry) => entry.id === item.id)),
      ])
      window.setTimeout(() => void queryClient.invalidateQueries({ queryKey: queryKeys.documents(knowledgeBaseId) }), 2_000)
    },
  })
}

export function useRetryDocument(knowledgeBaseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (documentId: string) => api.retryDocument(knowledgeBaseId, documentId),
    onSuccess: (updated) => {
      queryClient.setQueryData<KnowledgeDocument[]>(queryKeys.documents(knowledgeBaseId), (current = []) => current.map((item) => item.id === updated.id ? updated : item))
      window.setTimeout(() => void queryClient.invalidateQueries({ queryKey: queryKeys.documents(knowledgeBaseId) }), 1_400)
    },
  })
}

export function useUpdateDocumentChunkConfig(knowledgeBaseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ documentId, config }: { documentId: string; config: KnowledgeParseConfig }) => api.updateDocumentChunkConfig(documentId, config),
    onSuccess: () => { void queryClient.invalidateQueries({ queryKey: queryKeys.documents(knowledgeBaseId) }); void queryClient.invalidateQueries({ queryKey: queryKeys.knowledgeBases }) },
  })
}

export function useUpdateDocumentMetadata(knowledgeBaseId: string) {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: ({ documentId, metadata }: { documentId: string; metadata: DocumentBusinessMetadata }) => api.updateDocumentMetadata(documentId, metadata),
    onSuccess: (updated) => queryClient.setQueryData<KnowledgeDocument[]>(
      queryKeys.documents(knowledgeBaseId),
      (current = []) => current.map((item) => item.id === updated.id ? updated : item),
    ),
  })
}

export function useRetrievalTest(knowledgeBaseId: string) {
  return useMutation({
    mutationFn: (input: RetrievalSearchInput) => api.searchKnowledgeBase(knowledgeBaseId, input),
  })
}

export function useChatHistory(conversationId?: string) {
  return useQuery({
    queryKey: queryKeys.chat(conversationId ?? ''),
    queryFn: () => api.getChatHistory(conversationId!),
    enabled: Boolean(conversationId),
  })
}

export function useSendChatMessage() {
  return useMutation({ mutationFn: (input: ChatRequest) => api.sendChatMessage(input) })
}

export function useModels(enabled = true) {
  return useQuery({ queryKey: queryKeys.models, queryFn: api.getModels, enabled })
}

export function useCreateModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (input: CreateModelInput) => api.createModel(input),
    onSuccess: (created) => {
      queryClient.setQueryData(queryKeys.models, (current: typeof modelConfigs | undefined) => current ? [...current, created] : [created])
      void queryClient.invalidateQueries({ queryKey: queryKeys.models })
    },
  })
}

export function useTestModel() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (modelId: string) => api.testModel(modelId),
    onSuccess: (updated) => queryClient.setQueryData(queryKeys.models, (current: typeof modelConfigs | undefined) => current?.map((item) => item.key === updated.key ? updated : item)),
  })
}

export function useRuntimeLogs(filters: LogFilters) {
  return useQuery({
    queryKey: queryKeys.logs(filters),
    queryFn: () => api.getLogs(filters),
  })
}
