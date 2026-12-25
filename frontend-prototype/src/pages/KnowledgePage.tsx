import { useEffect, useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import {
  ArrowLeftOutlined,
  ArrowRightOutlined,
  CheckCircleFilled,
  CloudUploadOutlined,
  EditOutlined,
  EyeOutlined,
  FileExcelOutlined,
  FileImageOutlined,
  FileMarkdownOutlined,
  FilePdfOutlined,
  FileTextOutlined,
  TagsOutlined,
  MoreOutlined,
  PlusOutlined,
  ReloadOutlined,
  SearchOutlined,
  DatabaseOutlined,
  ExperimentOutlined,
  SettingOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { Button, Card, Divider, Dropdown, Empty, Form, Input, InputNumber, message, Modal, Pagination, Popconfirm, Segmented, Select, Space, Spin, Steps, Switch, Table, Tag, Tooltip, Upload } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import type { UploadFile } from 'antd'
import { DocumentStatusBadge } from '../components/StatusBadge'
import { PageHeader } from '../components/PageHeader'
import { env, shouldUseMockOnly } from '../config/env'
import { api, knowledgeChunkApi } from '../services/api'
import type { ChunkStrategy, DocumentBusinessMetadata, KnowledgeDocument, KnowledgeParseConfig, Role } from '../types'
import { useAgents, useCreateKnowledgeBase, useDocumentChunks, useImportDocuments, useKnowledgeBases, useKnowledgeChunks, useKnowledgeDocuments, useModels, useRetrievalTest, useRetryDocument, useUpdateDocumentChunkConfig, useUpdateDocumentMetadata, useUpdateKnowledgeBase } from '../hooks/useApi'

const { Dragger } = Upload
const { TextArea } = Input

const chunkOptions: Array<{ value: ChunkStrategy; label: string }> = [
  { value: 'smart', label: '智能切分' }, { value: 'length', label: '按长度切分' },
  { value: 'page', label: '按页切分' }, { value: 'heading', label: '按标题切分' },
  { value: 'regex', label: '按正则切分' }, { value: 'separator', label: '按符号切分' },
  { value: 'table_rows', label: '表格按行' },
  { value: 'parent_child', label: '父子分块' },
]
const defaultParseConfig: KnowledgeParseConfig = { strategy: 'smart', maxChars: 1200, overlapChars: 120, tableRowsPerChunk: 20, includeHeadingPrefix: true, regexPattern: '\\n{2,}', separators: ['。', '！', '？', '\n'] }
const creationChunkOptions = [
  { value: 'smart', label: '智能切分', description: '结合段落与文档结构，适合大多数资料。' },
  { value: 'length', label: '按长度切分', description: '按设定的最大长度和重叠长度切分。' },
  { value: 'page', label: '按页切分', description: '优先按文档页边界切分，适合分页资料。' },
  { value: 'heading', label: '按标题切分', description: '按照标题层级组织内容，适合结构清晰的文档。' },
  { value: 'regex', label: '按正则切分', description: '使用正则表达式匹配内容边界。' },
  { value: 'separator', label: '按符号切分', description: '使用指定符号或换行符划分内容。' },
  { value: 'table_rows', label: '表格按行', description: '按照表格行组织内容，适合报价表和清单。' },
  { value: 'parent_child', label: '父子分块', description: '按较小片段检索，并保留父块上下文。' },
] as const
const suggestedStrategy = (_file: UploadFile, fallback: ChunkStrategy): ChunkStrategy => creationChunkOptions.some((option) => option.value === fallback) ? fallback : 'smart'

const typeIcon: Record<string, ReactNode> = {
  PDF: <FilePdfOutlined />,
  Word: <FileTextOutlined />,
  Excel: <FileExcelOutlined />,
  CSV: <FileExcelOutlined />,
  图片: <FileImageOutlined />,
  Markdown: <FileMarkdownOutlined />,
}

export function KnowledgePage({ role, selectedId, onSelect, onOpenAgent, openSelected = false }: { role: Role; selectedId: string; onSelect: (id: string) => void; onOpenAgent: (id: string) => void; openSelected?: boolean }) {
  const [view, setView] = useState<'list' | 'detail'>(openSelected ? 'detail' : 'list')
  const [activeTab, setActiveTab] = useState('documents')
  const [createOpen, setCreateOpen] = useState(false)
  const [uploadOpen, setUploadOpen] = useState(false)
  const [uploadFiles, setUploadFiles] = useState<UploadFile[]>([])
  const [uploadStrategies, setUploadStrategies] = useState<Record<string, ChunkStrategy>>({})
  const [uploadConfigs, setUploadConfigs] = useState<Record<string, KnowledgeParseConfig>>({})
  const [uploadStep, setUploadStep] = useState(0)
  const [previewUid, setPreviewUid] = useState('')
  const [previewLoading, setPreviewLoading] = useState(false)
  const [previewResult, setPreviewResult] = useState<Awaited<ReturnType<typeof api.previewDocumentChunks>> | null>(null)
  const [metadataOpen, setMetadataOpen] = useState(false)
  const [metadataDocument, setMetadataDocument] = useState<KnowledgeDocument | null>(null)
  const [chunkDocument, setChunkDocument] = useState<KnowledgeDocument | null>(null)
  const [chunkForm] = Form.useForm()
  const [searchQuery, setSearchQuery] = useState('卫生间防水施工有什么验收要求？')
  const [chunkQuery, setChunkQuery] = useState('')
  const [knowledgeQuery, setKnowledgeQuery] = useState('')
  const [knowledgeStatus, setKnowledgeStatus] = useState('all')
  const [documentQuery, setDocumentQuery] = useState('')
  const [documentStatus, setDocumentStatus] = useState('all')
  const [viewDocument, setViewDocument] = useState<KnowledgeDocument | null>(null)
  const [storedPreview, setStoredPreview] = useState<Awaited<ReturnType<typeof api.previewDocumentChunks>> | null>(null)
  const [storedPreviewBusy, setStoredPreviewBusy] = useState(false)
  const [documentChunkQuery, setDocumentChunkQuery] = useState('')
  const [documentChunkPage, setDocumentChunkPage] = useState(1)
  const [draftOpen, setDraftOpen] = useState(false)
  const [draftContent, setDraftContent] = useState('')
  const [editingChunkId, setEditingChunkId] = useState<string>()
  const [savingChunk, setSavingChunk] = useState(false)
  const queryClient = useQueryClient()
  const [recallCount, setRecallCount] = useState(20)
  const [resultCount, setResultCount] = useState(6)
  const [rerankEnabled, setRerankEnabled] = useState(true)
  const [toast, contextHolder] = message.useMessage()
  const [createForm] = Form.useForm()
  const [metadataForm] = Form.useForm()
  const [settingsForm] = Form.useForm()
  const { data: knowledgeBases = [] } = useKnowledgeBases()
  const { data: agents = [] } = useAgents()
  const { data: models = [] } = useModels(role === 'admin')
  const documentChunks = useDocumentChunks(viewDocument?.id, (documentChunkPage - 1) * 100)
  const { data: documents = [], refetch: refreshDocuments, isFetching: documentsFetching } = useKnowledgeDocuments(selectedId)
  const chunks = useKnowledgeChunks(selectedId, chunkQuery, activeTab === 'chunks' && view === 'detail')
  const createKnowledgeBase = useCreateKnowledgeBase()
  const importDocuments = useImportDocuments(selectedId)
  const retryDocumentMutation = useRetryDocument(selectedId)
  const updateDocumentMetadata = useUpdateDocumentMetadata(selectedId)
  const updateDocumentChunkConfig = useUpdateDocumentChunkConfig(selectedId)
  const updateKnowledgeBase = useUpdateKnowledgeBase()
  const retrievalTest = useRetrievalTest(selectedId)

  const selectedKb = useMemo(
    () => knowledgeBases.find((item) => item.id === selectedId) ?? knowledgeBases[0],
    [knowledgeBases, selectedId],
  )
  const canManage = role !== 'user'

  const refreshChunks = async () => {
    await Promise.all([
      queryClient.invalidateQueries({queryKey:['document-chunks']}),
      queryClient.invalidateQueries({queryKey:['knowledge-chunks']}),
      queryClient.invalidateQueries({queryKey:['knowledge-bases']}),
      refreshDocuments(),
    ])
  }
  const saveChunk = async () => {
    if (!viewDocument || !draftContent.trim()) { toast.error('请输入分块内容'); return }
    setSavingChunk(true)
    try {
      if (editingChunkId) await knowledgeChunkApi.update(editingChunkId, draftContent.trim())
      else { await knowledgeChunkApi.create(viewDocument.id, draftContent.trim()); setDocumentChunkPage(Math.max(1, Math.ceil(((documentChunks.data?.total ?? 0) + 1) / 100))) }
      await refreshChunks(); setDraftOpen(false); setDraftContent(''); setEditingChunkId(undefined); toast.success('分块已保存，检索时将更新向量')
    } catch (error) { toast.error(error instanceof Error ? error.message : '保存失败') } finally { setSavingChunk(false) }
  }

  useEffect(() => { setStoredPreview(null) }, [viewDocument?.id])
  const previewStoredDocument = async () => {
    if (!viewDocument) return
    setStoredPreviewBusy(true)
    try {
      const response = await fetch(api.documentContentUrl(viewDocument.id))
      if (!response.ok) throw new Error('无法读取原文件')
      const blob = await response.blob()
      const file = new File([blob], viewDocument.name, { type: blob.type })
      setStoredPreview(await api.previewDocumentChunks(selectedId, file, viewDocument.chunkConfig ?? selectedKb?.parseConfig ?? defaultParseConfig))
    } catch (error) { toast.error(error instanceof Error ? error.message : '预览失败') }
    finally { setStoredPreviewBusy(false) }
  }

  useEffect(() => {
    if (!selectedKb) return
    const parseConfig = selectedKb.parseConfig ?? { strategy: 'smart' as const, maxChars: 1200, overlapChars: 120, tableRowsPerChunk: 20, includeHeadingPrefix: true, regexPattern: '\\n{2,}', separators: ['。', '！', '？', '\n'] }
    const retrievalConfig = selectedKb.retrievalConfig ?? { recallCount: 20, resultCount: 6, useRerank: true, contextTokenBudget: 4000, minRelevanceScore: 0 }
    settingsForm.setFieldsValue({
      name: selectedKb.name,
      description: selectedKb.description,
      ...parseConfig,
      ...retrievalConfig,
    })
    setRecallCount(retrievalConfig.recallCount)
    setResultCount(retrievalConfig.resultCount)
    setRerankEnabled(retrievalConfig.useRerank)
  }, [selectedKb, settingsForm])

  const openDetail = (id: string) => {
    onSelect(id)
    setView('detail')
    setActiveTab('documents')
    setViewDocument(null)
    setDocumentQuery('')
    setDocumentStatus('all')
  }

  const runImport = async () => {
    const files = uploadFiles.flatMap((file) => file.originFileObj ? [file.originFileObj as File] : [])
    try {
      const defaults = selectedKb?.parseConfig ?? defaultParseConfig
      const configs = uploadFiles.filter((file) => file.originFileObj).map((file) => ({ ...defaults, ...uploadConfigs[file.uid], strategy: uploadStrategies[file.uid] ?? suggestedStrategy(file, defaults.strategy) }))
      if (configs.some((config) => config.overlapChars >= config.maxChars)) { toast.error('相邻分段重叠必须小于最大分段长度'); return }
      const imported = await importDocuments.mutateAsync({ files, configs })
      setUploadOpen(false)
      setUploadFiles([])
      setUploadStrategies({})
      setUploadConfigs({})
      setUploadStep(0)
      setPreviewResult(null)
      setPreviewUid('')
      const failed = imported.filter((item) => item.status === 'failed')
      if (failed.length) toast.error(`${failed.length} 个文件处理失败：${failed[0].errorMessage ?? '请查看任务详情'}`)
      else if (imported.some((item) => item.status === 'processing')) toast.info('资料已提交，正在构建索引')
      else toast.success(`${imported.length} 个文件已完成导入`)
    } catch (error) {
      toast.error(error instanceof Error ? error.message : '资料导入失败，请稍后重试')
    }
  }

  const previewFile = async (file: UploadFile) => {
    if (!file.originFileObj) return
    setPreviewUid(file.uid)
    setPreviewResult(null)
    setPreviewLoading(true)
    try {
      const defaults = selectedKb?.parseConfig ?? defaultParseConfig
      setPreviewResult(await api.previewDocumentChunks(selectedId, file.originFileObj as File, { ...defaults, ...uploadConfigs[file.uid], strategy: uploadStrategies[file.uid] ?? suggestedStrategy(file, defaults.strategy) }))
    } catch (error) {
      toast.error(error instanceof Error ? error.message : '切块预览失败')
    } finally {
      setPreviewLoading(false)
    }
  }

  const runSearch = () => {
    if (!searchQuery.trim()) return
    retrievalTest.mutate({ query: searchQuery, recallCount, resultCount, rerank: rerankEnabled }, {
      onError: (error) => toast.error(error instanceof Error ? error.message : '检索测试失败'),
    })
  }

  const saveKnowledgeSettings = async () => {
    if (!selectedKb) return
    try {
      const values = await settingsForm.validateFields()
      await updateKnowledgeBase.mutateAsync({
        knowledgeBaseId: selectedKb.id,
        input: {
          name: values.name,
          description: values.description ?? '',
          parseConfig: { ...(selectedKb.parseConfig ?? defaultParseConfig), strategy: values.strategy, maxChars: values.maxChars, overlapChars: values.overlapChars, regexPattern: values.regexPattern ?? '\\n{2,}', separators: values.separators ?? defaultParseConfig.separators },
          retrievalConfig: {
            recallCount: values.recallCount,
            resultCount: values.resultCount,
            useRerank: values.useRerank,
            contextTokenBudget: values.contextTokenBudget,
            minRelevanceScore: values.minRelevanceScore,
          },
        },
      })
      setRecallCount(values.recallCount)
      setResultCount(values.resultCount)
      setRerankEnabled(values.useRerank)
      toast.success('知识库设置已保存')
    } catch (error) {
      if (error instanceof Error) toast.error(error.message)
    }
  }

  const retryDocument = async (id: string) => {
    try {
      const result = await retryDocumentMutation.mutateAsync(id)
      if (result.status === 'failed') toast.error(result.errorMessage ?? '重新处理失败，请检查模型配置')
      else toast.success(result.status === 'ready' ? '文档已重新处理完成' : '已提交重新处理任务')
    } catch (error) {
      toast.error(error instanceof Error ? error.message : '重新处理失败')
    }
  }

  const saveDocumentChunkConfig = async () => {
    if (!chunkDocument) return
    try {
      const config = await chunkForm.validateFields() as KnowledgeParseConfig
      await updateDocumentChunkConfig.mutateAsync({ documentId: chunkDocument.id, config: { ...(chunkDocument.chunkConfig ?? selectedKb?.parseConfig ?? defaultParseConfig), ...config } })
      setChunkDocument(null)
      toast.success('文档切块设置已保存并重新处理')
    } catch (error) {
      if (error instanceof Error) toast.error(error.message)
    }
  }

  const openMetadata = (document: KnowledgeDocument) => {
    const metadata = document.metadata ?? { time: [], version: '', subjects: [], owners: [], keywords: [], possibleQuestions: [], summary: '' }
    setMetadataDocument(document)
    metadataForm.setFieldsValue({
      ...metadata,
      possibleQuestions: metadata.possibleQuestions.join('\n'),
    })
    setMetadataOpen(true)
  }

  const saveMetadata = async () => {
    if (!metadataDocument) return
    try {
      const values = await metadataForm.validateFields()
      const metadata: DocumentBusinessMetadata = {
        time: values.time ?? [],
        version: values.version ?? '',
        subjects: values.subjects ?? [],
        owners: values.owners ?? [],
        keywords: values.keywords ?? [],
        possibleQuestions: String(values.possibleQuestions ?? '').split('\n').map((item) => item.trim()).filter(Boolean),
        summary: values.summary ?? '',
      }
      await updateDocumentMetadata.mutateAsync({ documentId: metadataDocument.id, metadata })
      setMetadataOpen(false)
      toast.success('元数据已保存并更新检索索引')
    } catch (error) {
      if (error instanceof Error) toast.error(error.message)
    }
  }

  const createKnowledge = async () => {
    try {
      const values = await createForm.validateFields()
      const created = await createKnowledgeBase.mutateAsync({ name: values.name, description: values.description, embeddingModel: values.embeddingModel })
      createForm.resetFields()
      setCreateOpen(false)
      openDetail(created.id)
      setUploadFiles([])
      setUploadStrategies({})
      setUploadConfigs({})
      setUploadStep(0)
      setPreviewResult(null)
      setPreviewUid('')
      setUploadOpen(true)
      toast.success('知识库已创建，请继续导入文件并设置切块方式')
    } catch (error) {
      if (error instanceof Error) toast.error(error.message)
    }
  }

  if (view === 'list') {
    return (
      <div className="page-container knowledge-list-page">
        {contextHolder}
        <PageHeader
          eyebrow="KNOWLEDGE BASES"
          title={canManage ? '知识库' : '知识库浏览'}
          description={canManage ? '管理企业知识资产。每个导入的文件可以使用不同的切块方式，构建前先预览效果。' : '查看当前可用于在线问答的全部企业知识库。'}
          actions={canManage ? <Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateOpen(true)}>新建知识库</Button> : undefined}
        />
        <div className="list-toolbar">
          <Input prefix={<SearchOutlined />} placeholder="搜索知识库名称或描述" value={knowledgeQuery} onChange={(event) => setKnowledgeQuery(event.target.value)} allowClear />
          <div><Select value={knowledgeStatus} onChange={setKnowledgeStatus} options={[{ value: 'all', label: '全部状态' }, { value: 'healthy', label: '运行正常' }, { value: 'updating', label: '正在更新' }]} /></div>
        </div>
        <div className="kb-card-grid">
          {knowledgeBases.filter((kb) => (knowledgeStatus === 'all' || kb.status === knowledgeStatus) && `${kb.name} ${kb.description}`.toLowerCase().includes(knowledgeQuery.trim().toLowerCase())).map((kb) => {
            const refs = agents.filter((agent) => agent.knowledgeBaseIds.includes(kb.id))
            const embeddingModel = kb.embeddingModelConfigId ? models.find((model) => model.key === kb.embeddingModelConfigId) : models.find((model) => model.type === 'Embedding' && model.isDefault)
            const embeddingLabel = embeddingModel?.modelId ?? (kb.embeddingModelConfigId ? '已指定模型' : '系统默认模型')
            return (
            <Card key={kb.id} bordered={false} className="kb-card" onClick={() => openDetail(kb.id)}>
              <div className="kb-card-top"><span className="kb-large-icon"><DatabaseOutlined /></span><div className="kb-card-identity"><h3>{kb.name}</h3><div><Tag>通用知识库</Tag>{kb.failedDocumentCount ? <Tag color="error">{kb.failedDocumentCount} 个文件失败</Tag> : <Tag className={kb.status === 'healthy' ? 'health-tag healthy' : 'health-tag updating'}>{kb.status === 'healthy' ? '可用' : '更新中'}</Tag>}</div></div>{canManage && <Dropdown trigger={['click']} menu={{ items: [{ key: 'documents', label: '查看数据集' }, { key: 'settings', label: '配置知识库' }], onClick: ({ key, domEvent }) => { domEvent.stopPropagation(); openDetail(kb.id); setActiveTab(key) } }}><Button type="text" icon={<MoreOutlined />} aria-label={`${kb.name}更多操作`} onClick={(event) => event.stopPropagation()} /></Dropdown>}</div>
              <p>{kb.description || '暂无知识库说明'}</p>
              <div className="kb-metrics"><span><strong>{kb.documentCount}</strong> 个文件</span><span><strong>{kb.chunkCount.toLocaleString()}</strong> 个分块</span><span title={embeddingLabel}>{embeddingLabel}</span></div>
              <div className="kb-card-footer"><span>{refs.length ? `被 ${refs.length} 个应用引用：${refs.map((agent) => agent.name).join('、')}` : '暂无应用引用'}</span><ArrowRightOutlined /></div>
            </Card>
          )})}
          {canManage && <button className="kb-create-card" onClick={() => setCreateOpen(true)}><span><PlusOutlined /></span><strong>新建知识库</strong><small>创建新的企业知识空间</small></button>}
        </div>
        <Modal title="新建知识库" open={createOpen} onCancel={() => setCreateOpen(false)} okText="创建并导入文件" cancelText="取消" confirmLoading={createKnowledgeBase.isPending} onOk={() => void createKnowledge()}>
          <Form form={createForm} layout="vertical" className="modal-form">
            <Form.Item name="name" label="知识库名称" rules={[{ required: true, message: '请输入知识库名称' }]}><Input placeholder="例如：财务制度" /></Form.Item>
            <Form.Item name="description" label="用途说明"><TextArea rows={3} placeholder="描述收录内容和适用范围" /></Form.Item>
            <Form.Item name="embeddingModel" label="Embedding 模型" extra={role === 'admin' ? '不选择时使用系统默认模型。' : '使用系统默认模型，由管理员配置。'}><Select allowClear disabled={role !== 'admin'} placeholder="使用系统默认模型" options={models.filter((item)=>item.type === 'Embedding').map((item)=>({value:item.key,label:`${item.provider} · ${item.modelId}`}))} /></Form.Item>
          </Form>
        </Modal>
      </div>
    )
  }

  const documentColumns = [
    {
      title: '名称', dataIndex: 'name', key: 'name',
      render: (name: string, record: KnowledgeDocument) => <button className="file-name-cell file-name-button" onClick={() => { setViewDocument(record); setDocumentChunkQuery(''); setDocumentChunkPage(1) }}><span className={`document-icon doc-${record.type.toLowerCase()}`}>{typeIcon[record.type] ?? <FileTextOutlined />}</span><div><strong>{name}</strong><span>{record.type} · {record.size}</span></div></button>,
    },
    { title: '切块方式', key: 'chunkStrategy', width: 120, render: (_: unknown, record: KnowledgeDocument) => <Tag color="blue">{chunkOptions.find((option) => option.value === (record.chunkConfig?.strategy ?? selectedKb?.parseConfig?.strategy ?? 'smart'))?.label}</Tag> },
    { title: '分块数', dataIndex: 'chunks', key: 'chunks', width: 85, render: (value: number) => value ? value : '—' },
    { title: '状态', dataIndex: 'status', key: 'status', width: 240, render: (_: unknown, record: KnowledgeDocument) => <div><DocumentStatusBadge status={record.status} progress={record.progress} />{record.status === 'failed' && record.errorMessage && <div style={{ color: '#b42318', fontSize: 12, marginTop: 6, lineHeight: 1.5 }}>{record.errorMessage}</div>}</div> },
    { title: '更新时间', dataIndex: 'updatedAt', key: 'updatedAt', width: 120 },
    {
      title: '操作', key: 'actions', width: 170,
      render: (_: unknown, record: KnowledgeDocument) => <Space size={0}>{record.status === 'failed' && canManage ? <Button type="link" size="small" onClick={() => retryDocument(record.id)}>重新处理</Button> : canManage && <Button type="link" size="small" onClick={() => { setChunkDocument(record); chunkForm.setFieldsValue(record.chunkConfig ?? selectedKb?.parseConfig ?? defaultParseConfig) }}>重新切块</Button>}<Tooltip title="查看与编辑元数据"><Button type="text" icon={<EyeOutlined />} aria-label={`查看${record.name}的元数据`} onClick={() => openMetadata(record)} /></Tooltip></Space>,
    },
  ]

  const documentsTab = (
    <div className="tab-panel">
      <div className="dataset-heading"><div><strong>数据集</strong><p>每个文件可独立设置切块方式，重新处理不会修改其他文件。</p></div>{canManage && <Space><Button icon={<ReloadOutlined />} loading={documentsFetching} onClick={() => void refreshDocuments()}>刷新列表</Button><Button type="primary" icon={<CloudUploadOutlined />} onClick={() => setUploadOpen(true)}>导入数据</Button></Space>}</div>
      <div className="dataset-filters"><Segmented aria-label="文件状态筛选" value={documentStatus} onChange={(value) => setDocumentStatus(String(value))} options={[{ label: '全部', value: 'all' }, { label: '已就绪', value: 'ready' }, { label: '索引中', value: 'processing' }, { label: `失败${documents.filter((doc) => doc.status === 'failed').length ? ` ${documents.filter((doc) => doc.status === 'failed').length}` : ''}`, value: 'failed' }]} /><Input prefix={<SearchOutlined />} placeholder="搜索文件名" allowClear value={documentQuery} onChange={(event) => setDocumentQuery(event.target.value)} /></div>
      <Table rowKey="id" columns={documentColumns} dataSource={documents.filter((doc) => (documentStatus === 'all' || doc.status === documentStatus) && doc.name.toLowerCase().includes(documentQuery.trim().toLowerCase()))} pagination={{ pageSize: 6, hideOnSinglePage: true }} className="document-table" />
    </div>
  )

  const fileDetails = viewDocument && <div className="document-detail-panel">
    <button className="back-link" onClick={() => setViewDocument(null)}><ArrowLeftOutlined /> 返回数据集</button>
    <div className="document-detail-heading"><div><h2><FileTextOutlined /> {viewDocument.name}</h2><p>{chunkOptions.find((option) => option.value === (viewDocument.chunkConfig?.strategy ?? selectedKb?.parseConfig?.strategy ?? 'smart'))?.label} · {viewDocument.size} · {documentChunks.data?.total ?? viewDocument.chunks} 个片段</p></div><Space>{!shouldUseMockOnly && env.apiBaseUrl && <Button href={api.documentContentUrl(viewDocument.id)} target="_blank" rel="noreferrer">下载原文件</Button>}{canManage && <Button loading={storedPreviewBusy} title="扫描件或图片预览可能调用云端 OCR" onClick={() => void previewStoredDocument()}>预览切块</Button>}{canManage && <Button type="primary" icon={<PlusOutlined />} onClick={() => { setEditingChunkId(undefined); setDraftContent(''); setDraftOpen(true) }}>新增分块</Button>}</Space></div>
    {storedPreview && <div className="chunk-preview"><strong>即时切块预览 · {storedPreview.total} 块</strong><p>预览重新解析原文件，不写入索引；仅已完成索引的片段可用于检索。{storedPreview.total > storedPreview.items.length ? `显示前 ${storedPreview.items.length} 块。` : ''}</p>{storedPreview.warnings.map((warning) => <p key={warning}>{warning}</p>)}{storedPreview.items.map((item, index) => <div key={index}><b>#{index + 1} {item.heading_path.join(' / ')}</b><small>{item.content.length} 字 · 约 {item.token_count} tokens</small><p>{item.content}</p></div>)}<Button onClick={() => setStoredPreview(null)}>关闭预览</Button></div>}
    <div className="document-detail-search"><Input prefix={<SearchOutlined />} placeholder="搜索当前页分块内容" value={documentChunkQuery} onChange={(event) => setDocumentChunkQuery(event.target.value)} allowClear /><span>分块内容与元数据来自当前文件</span></div>
    <div className="chunk-list">{documentChunks.isLoading ? <Spin /> : documentChunks.isError ? <Empty description="获取分块失败，请检查后端连接" /> : !documentChunks.data?.items.length ? <Empty description="该文件暂无分块" /> : documentChunks.data.items.filter((chunk) => chunk.content.toLowerCase().includes(documentChunkQuery.trim().toLowerCase())).map((chunk) => <Card key={chunk.id} className="chunk-card"><div className="chunk-head"><div><Tag>片段 #{chunk.ordinal + 1}</Tag><Tag>{chunk.contentType === 'metadata' ? '元数据索引' : chunk.contentType === 'table' ? '表格' : '正文'}</Tag></div><Space><span>约 {chunk.tokenCount} Tokens</span>{canManage && chunk.contentType !== 'metadata' && <><Button size="small" onClick={() => { setEditingChunkId(chunk.id); setDraftContent(chunk.content); setDraftOpen(true) }}>编辑</Button><Popconfirm title="删除此分块？" description="该分块会从知识检索中移除。" onConfirm={async () => { try { await knowledgeChunkApi.remove(chunk.id); await refreshChunks(); toast.success('分块已删除') } catch (error) { toast.error(error instanceof Error ? error.message : '删除失败') } }}><Button size="small" danger>删除</Button></Popconfirm></>}</Space></div><p>{chunk.content}</p></Card>)}</div>
    {(documentChunks.data?.total ?? 0) > 100 && <Pagination current={documentChunkPage} pageSize={100} total={documentChunks.data?.total} onChange={setDocumentChunkPage} showSizeChanger={false} />}
    <Modal title={editingChunkId ? '编辑分块' : '新增分块'} open={draftOpen} onCancel={() => setDraftOpen(false)} onOk={() => void saveChunk()} confirmLoading={savingChunk} okText="保存"><p>保存后将进入知识库，下一次检索时生成或更新向量；重新切块会覆盖手工修改。</p><TextArea rows={6} value={draftContent} onChange={(event) => setDraftContent(event.target.value)} placeholder="输入分块内容" /></Modal>
  </div>

  const chunksTab = (
    <div className="tab-panel">
      <div className="tab-toolbar"><Input prefix={<SearchOutlined />} placeholder="搜索知识片段内容" allowClear value={chunkQuery} onChange={(event) => setChunkQuery(event.target.value)} /><span>共 {chunks.data?.total ?? 0} 个片段{(chunks.data?.total ?? 0) > 100 ? '，显示前 100 个' : ''}</span></div>
      <div className="chunk-list">
        {chunks.isError ? <Empty description="获取片段失败，请检查后端连接" /> : !chunks.isLoading && !chunks.data?.items.length ? <Empty description="暂无知识片段" /> : chunks.data?.items.map((item) => <Card key={item.id} bordered={false} className="chunk-card"><div className="chunk-head"><div><Tag>片段 #{item.ordinal + 1}</Tag><strong>{documents.find((document) => document.id === item.documentId)?.name ?? '来源文档'}</strong></div><Space><span>约 {item.tokenCount} Tokens</span></Space></div><p>{item.content}</p><div className="chunk-tags"><Tag>{item.contentType === 'metadata' ? '元数据' : item.contentType === 'table' ? '表格' : '正文'}</Tag></div></Card>)}
      </div>
    </div>
  )

  const searchTab = (
    <div className="retrieval-layout">
      <section className="retrieval-console">
        <div className="console-heading"><div><strong>检索测试</strong><span>在接入问答前检查召回和重排效果</span></div><Tag color="blue">混合检索</Tag></div>
        <label>测试问题</label><TextArea rows={4} value={searchQuery} onChange={(event) => setSearchQuery(event.target.value)} placeholder="输入一个真实业务问题" />
        <div className="search-settings"><label>召回数量<InputNumber value={recallCount} min={1} max={100} onChange={(value) => setRecallCount(value ?? 20)} /></label><label>返回结果<InputNumber value={resultCount} min={1} max={20} onChange={(value) => setResultCount(value ?? 6)} /></label><label><span>启用 Rerank</span><Switch checked={rerankEnabled} onChange={setRerankEnabled} /></label></div>
        <Button type="primary" block icon={<ThunderboltOutlined />} loading={retrievalTest.isPending} onClick={runSearch}>开始检索</Button>
        <Divider />
        <div className="pipeline-steps"><div><span>1</span><strong>召回与关键词融合</strong><small>{retrievalTest.data ? `${retrievalTest.data.retrievalMs} ms` : '待运行'}</small></div><i /><div><span>2</span><strong>Rerank</strong><small>{retrievalTest.data ? `${retrievalTest.data.rerankMs} ms` : '待运行'}</small></div></div>
      </section>
      <section className="retrieval-results">
        <div className="result-heading"><div><strong>检索结果</strong><span>{retrievalTest.data ? `共召回 ${retrievalTest.data.recalled} 个片段，展示 ${retrievalTest.data.items.length} 条` : '输入问题并开始检索'}</span></div>{retrievalTest.data && <Tag icon={<CheckCircleFilled />}>总耗时 {retrievalTest.data.totalMs} ms</Tag>}</div>
        {retrievalTest.isPending ? <div className="result-loading"><Spin size="large" /><span>正在检索知识片段…</span></div> : !retrievalTest.data ? <Empty description="还没有检索结果" /> : !retrievalTest.data.items.length ? <Empty description="未找到相关片段" /> : retrievalTest.data.items.map((item, index) => <Card key={item.id} bordered={false} className="result-card"><div className="result-rank">{index + 1}</div><div className="result-card-body"><div className="result-card-head"><span><FileTextOutlined /> {item.file}</span><div><Tag color="blue">相关度 {item.score.toFixed(2)}</Tag></div></div><p>{item.excerpt}</p><div><Tag>{item.knowledgeBase}</Tag><span>片段 #{item.id}</span></div></div></Card>)}
      </section>
    </div>
  )

  const settingsTab = (
    <Form form={settingsForm} layout="vertical" disabled={!canManage} className="settings-layout">
      <Card bordered={false} className="settings-card settings-basic" title={<div className="settings-card-heading"><strong>基础信息</strong><span>设置知识库的名称和用途</span></div>}>
        <Form.Item name="name" label="知识库名称" rules={[{ required: true, message: '请输入知识库名称' }]}><Input placeholder="输入知识库名称" /></Form.Item>
        <Form.Item name="description" label="用途说明"><TextArea rows={3} placeholder="描述知识库的内容和适用场景" /></Form.Item>
      </Card>
      <Card bordered={false} className="settings-card settings-retrieval" title={<div className="settings-card-heading"><strong>检索设置</strong><span>控制召回范围、结果数量和上下文</span></div>}>
        <div className="settings-form-grid"><Form.Item name="recallCount" label="初始召回数量"><InputNumber min={1} max={100} /></Form.Item><Form.Item name="resultCount" label="最终返回数量"><InputNumber min={1} max={20} /></Form.Item><Form.Item name="contextTokenBudget" label="上下文预算（Tokens）"><InputNumber min={100} max={32000} step={500} /></Form.Item><Form.Item name="minRelevanceScore" label="最低相关度"><InputNumber min={0} max={1} step={0.05} /></Form.Item></div>
        <div className="settings-switch-row"><div><strong>启用 Rerank</strong><span>对召回结果重新排序，提高内容相关性</span></div><Form.Item name="useRerank" valuePropName="checked" noStyle><Switch aria-label="默认启用 Rerank" /></Form.Item></div>
      </Card>
      <Card bordered={false} className="settings-card settings-chunk" title={<div className="settings-card-heading"><strong>默认处理方式</strong><span>仅对新导入的文件生效，已导入文件保留原切块配置</span></div>}>
        <Form.Item name="strategy" label="默认切块方式" rules={[{ required: true }]}><Select options={chunkOptions} /></Form.Item>
        <div className="settings-form-grid"><Form.Item name="maxChars" label="最大分段长度（字符）" rules={[{ required: true }]}><InputNumber min={100} max={6000} /></Form.Item><Form.Item name="overlapChars" label="相邻分段重叠（字符）" dependencies={['maxChars']} rules={[{ required: true }, ({ getFieldValue }) => ({ validator(_, value) { return value < getFieldValue('maxChars') ? Promise.resolve() : Promise.reject(new Error('重叠长度必须小于最大分段长度')) } })]}><InputNumber min={0} max={1000} /></Form.Item></div>
        <Form.Item name="regexPattern" label="正则表达式（使用正则切分时）"><Input /></Form.Item>
        <Form.Item name="separators" label="切分符号（使用符号切分时）"><Select mode="tags" options={[{ value: '。', label: '中文句号' }, { value: '！', label: '中文感叹号' }, { value: '？', label: '中文问号' }, { value: '\n', label: '换行符' }]} /></Form.Item>
      </Card>
      <Card bordered={false} className="settings-card settings-sharing" title={<div className="settings-card-heading"><strong>共享范围</strong><span>当前知识库对系统内所有角色共享</span></div>}>
        <div className="sharing-status"><Tag color="green">全部角色可使用</Tag><p>管理员、知识库管理人员和使用者共享此知识库。使用者可通过 AI 应用使用知识；管理操作按所选角色展示。</p><p>当前系统无需登录，角色由使用者自行选择，不能用于身份验证或真实访问权限隔离。</p></div>
      </Card>
      {canManage && <div className="settings-actions"><span>检索设置用于知识库检索测试和普通对话；文件切块配置在导入时或文件设置中调整。</span><Button type="primary" loading={updateKnowledgeBase.isPending} onClick={() => void saveKnowledgeSettings()}>保存设置</Button></div>}
    </Form>
  )

  if (!selectedKb) return <Empty description="暂无知识库" />

  const navigation = [
    { key: 'documents', label: '数据集', icon: <FileTextOutlined /> },
    ...(canManage ? [{ key: 'search', label: '检索测试', icon: <ExperimentOutlined /> }, { key: 'settings', label: '配置', icon: <SettingOutlined /> }, { key: 'chunks', label: '知识片段', icon: <DatabaseOutlined /> }] : []),
  ]
  const referencedAgents = agents.filter((agent) => agent.knowledgeBaseIds.includes(selectedKb.id))
  return (
    <div className="page-container kb-detail-page kb-workspace-page">
      {contextHolder}
      <div className="kb-workspace">
        <aside className="kb-workspace-sidebar">
          <button className="back-link" onClick={() => setView('list')}><ArrowLeftOutlined /> 全部知识库</button>
          <div className="kb-workspace-identity"><span className="kb-workspace-icon"><DatabaseOutlined /></span><div><h1>{selectedKb.name}</h1><span>知识库</span></div></div>
          <nav className="kb-workspace-nav" aria-label="知识库导航">{navigation.map((item) => <button key={item.key} className={activeTab === item.key ? 'active' : ''} aria-current={activeTab === item.key ? 'page' : undefined} onClick={() => { setActiveTab(item.key); setViewDocument(null) }}>{item.icon}<span>{item.label}</span></button>)}</nav>
          <dl className="kb-workspace-stats"><div><dt>文件</dt><dd>{selectedKb.documentCount}</dd></div><div><dt>分块</dt><dd>{selectedKb.chunkCount.toLocaleString()}</dd></div><div><dt>索引模型</dt><dd>{(selectedKb.embeddingModelConfigId ? models.find((model) => model.key === selectedKb.embeddingModelConfigId) : models.find((model) => model.type === 'Embedding' && model.isDefault))?.modelId ?? (selectedKb.embeddingModelConfigId ? '已指定模型' : '系统默认')}</dd></div><div><dt>状态</dt><dd><Tag color={selectedKb.failedDocumentCount ? 'error' : selectedKb.status === 'healthy' ? 'green' : 'processing'}>{selectedKb.failedDocumentCount ? `${selectedKb.failedDocumentCount} 个文件失败` : selectedKb.status === 'healthy' ? '可用' : '更新中'}</Tag></dd></div></dl>
          <div className="kb-workspace-refs"><strong>引用本库的应用</strong>{referencedAgents.length ? referencedAgents.map((agent) => canManage ? <button className="kb-ref-link" key={agent.id} onClick={() => onOpenAgent(agent.id)}><span>◌</span>{agent.name}</button> : <div key={agent.id}><span>◌</span>{agent.name}</div>) : <p>暂无应用引用</p>}</div>
        </aside>
        <main className="kb-workspace-main">
          {activeTab === 'documents' ? (viewDocument ? fileDetails : documentsTab) : activeTab === 'search' ? <><div className="kb-workspace-title"><h2>检索测试</h2><p>用实际问题检查知识召回效果。</p></div>{searchTab}</> : activeTab === 'settings' ? <><div className="kb-workspace-title"><h2>配置</h2><p>管理知识库基础信息、检索与默认处理方式。</p></div>{settingsTab}</> : <><div className="kb-workspace-title"><h2>知识片段</h2><p>查看知识库中的片段内容。</p></div>{chunksTab}</>}
        </main>
      </div>

      <Modal title="导入知识" className="agent-config-modal" centered open={uploadOpen} onCancel={() => !importDocuments.isPending && setUploadOpen(false)} width={860} footer={<><Button onClick={() => uploadStep ? setUploadStep(uploadStep - 1) : setUploadOpen(false)} disabled={importDocuments.isPending || previewLoading}>{uploadStep ? '上一步' : '取消'}</Button>{uploadStep < 2 ? <Button type="primary" disabled={!uploadFiles.length || previewLoading} onClick={() => setUploadStep(uploadStep + 1)}>下一步</Button> : <Button type="primary" loading={importDocuments.isPending} onClick={() => void runImport()}>{importDocuments.isPending ? '正在提交' : '开始导入'}</Button>}</>}>
        <Steps size="small" current={uploadStep} items={[{ title: '选择文件' }, { title: '数据处理与预览' }, { title: '确认导入' }]} />
        {uploadStep === 0 && <div className="upload-step-content">
        <div className="upload-intro"><strong>上传企业资料</strong><span>支持 PDF、Word、Markdown、Excel、CSV 与常见图片格式。扫描件和图片会使用云端 OCR。</span></div>
        <Dragger multiple beforeUpload={() => false} fileList={uploadFiles} onChange={({ fileList }) => setUploadFiles(fileList)} accept=".pdf,.docx,.md,.txt,.xlsx,.csv,.png,.jpg,.jpeg,.webp">
          <p className="ant-upload-drag-icon"><CloudUploadOutlined /></p><p className="ant-upload-text">拖拽文件到这里，或点击选择文件</p><p className="ant-upload-hint">单个文件建议不超过 50 MB，可一次上传多个文件</p>
        </Dragger>
        <div className="format-row"><span><FilePdfOutlined /> PDF</span><span><FileTextOutlined /> Word</span><span><FileMarkdownOutlined /> Markdown</span><span><FileExcelOutlined /> 表格</span><span><FileImageOutlined /> 图片 / OCR</span></div>
        </div>}
        {uploadStep === 1 && <div className="upload-step-content"><div className="upload-chunk-options"><strong>选择切块方式</strong><p>为每个文件选择切块方式并设置参数，可先预览结果。扫描件和图片预览会调用云端 OCR，可能产生费用。</p>{uploadFiles.map((file) => {
          const config = { ...(selectedKb.parseConfig ?? defaultParseConfig), ...uploadConfigs[file.uid] }
          const update = (changes: Partial<KnowledgeParseConfig>) => { setUploadConfigs((current) => ({ ...current, [file.uid]: { ...config, ...changes } })); if (previewUid === file.uid) setPreviewResult(null) }
          const strategy = uploadStrategies[file.uid] ?? suggestedStrategy(file, config.strategy)
          return <section className="upload-file-config" key={file.uid}>
            <div className="upload-file-config-head"><span title={file.name}>{file.name}</span><Button loading={previewLoading && previewUid === file.uid} disabled={previewLoading} onClick={() => void previewFile(file)}>预览切块</Button></div>
            <div className="upload-strategy-grid" role="radiogroup" aria-label={`${file.name} 切块方式`}>
              {creationChunkOptions.map((option) => <button type="button" role="radio" aria-checked={strategy === option.value} className={`upload-strategy-card ${strategy === option.value ? 'selected' : ''}`} key={option.value} onClick={() => { setUploadStrategies((current) => ({ ...current, [file.uid]: option.value })); if (previewUid === file.uid) setPreviewResult(null) }}><strong>{option.label}</strong><span>{option.description}</span></button>)}
            </div>
            <div className="upload-file-parameters"><label>最大长度（字符） <InputNumber min={100} max={6000} value={config.maxChars} onChange={(value) => value != null && update({ maxChars: value })} /></label><label>重叠长度（字符） <InputNumber min={0} max={1000} value={config.overlapChars} onChange={(value) => value != null && update({ overlapChars: value })} /></label>{strategy === 'table_rows' && <label>每块表格行数 <InputNumber min={1} max={200} value={config.tableRowsPerChunk} onChange={(value) => value != null && update({ tableRowsPerChunk: value })} /></label>}{strategy === 'regex' && <label>正则表达式 <Input value={config.regexPattern} onChange={(event) => update({ regexPattern: event.target.value })} /></label>}{strategy === 'separator' && <label>切分符号 <Select mode="tags" value={config.separators} onChange={(value: string[]) => update({ separators: value })} /></label>}</div>
          </section>
        })}</div>
          {previewResult && <div className="chunk-preview"><strong>{previewResult.filename} · 分块预览</strong><p>共 {previewResult.total} 块 · 平均 {previewResult.average_chars} 字 · 最长 {previewResult.max_chars} 字{previewResult.total > previewResult.items.length ? ` · 显示前 ${previewResult.items.length} 块` : ''}</p>{previewResult.warnings.map((warning) => <p key={warning}>{warning}</p>)}{previewResult.items.map((item, index) => <div key={index}><b>#{index + 1} {item.heading_path.join(' / ')}</b><small>{item.parent_content ? '子块 · ' : ''}{item.content.length} 字 · 约 {item.token_count} tokens</small><p>{item.content}</p>{item.parent_content && <details><summary>查看父块上下文</summary><p>{item.parent_content}</p></details>}</div>)}</div>}
        </div>}
        {uploadStep === 2 && <div className="upload-step-content"><div className="upload-chunk-options"><strong>确认导入</strong><p>导入后将解析文档、抽取元数据并构建知识库索引。</p>{uploadFiles.map((file) => <div key={file.uid}><span>{file.name}</span><Tag>{chunkOptions.find((item) => item.value === (uploadStrategies[file.uid] ?? suggestedStrategy(file, selectedKb.parseConfig?.strategy ?? 'smart')))?.label}</Tag></div>)}</div></div>}
      </Modal>

      <Modal
        title={`文档切块配置 · ${chunkDocument?.name ?? ''}`}
        open={Boolean(chunkDocument)}
        onCancel={() => !updateDocumentChunkConfig.isPending && setChunkDocument(null)}
        onOk={() => void saveDocumentChunkConfig()}
        okText="保存并重新处理"
        confirmLoading={updateDocumentChunkConfig.isPending}
      >
        <p>只重新处理当前文档，其他文件不受影响。</p>
        <Form form={chunkForm} layout="vertical">
          <Form.Item name="strategy" label="切块方式" rules={[{ required: true }]}><Select options={chunkOptions} /></Form.Item>
          <div className="form-two-col"><Form.Item name="maxChars" label="最大分段长度" rules={[{ required: true }]}><InputNumber min={100} max={6000} /></Form.Item><Form.Item name="overlapChars" label="相邻分段重叠" dependencies={['maxChars']} rules={[{ required: true }, ({ getFieldValue }) => ({ validator(_, value) { return value < getFieldValue('maxChars') ? Promise.resolve() : Promise.reject(new Error('重叠长度必须小于最大分段长度')) } })]}><InputNumber min={0} max={1000} /></Form.Item></div>
          <Form.Item name="regexPattern" label="正则表达式"><Input /></Form.Item><Form.Item name="separators" label="切分符号"><Select mode="tags" /></Form.Item>
        </Form>
      </Modal>

      <Modal
        title={`文档元数据 · ${metadataDocument?.name ?? ''}`}
        open={metadataOpen}
        onCancel={() => !updateDocumentMetadata.isPending && setMetadataOpen(false)}
        width={760}
        okText="保存并更新索引"
        cancelText="取消"
        confirmLoading={updateDocumentMetadata.isPending}
        onOk={() => void saveMetadata()}
        okButtonProps={{ disabled: !canManage }}
      >
        <div className="metadata-summary-banner">
          <TagsOutlined />
          <div><strong>自动抽取结果可人工校正</strong><span>保存后系统会同步更新元数据索引片段，后续检索与问答立即使用新内容。</span></div>
        </div>
        <Form form={metadataForm} layout="vertical" disabled={!canManage} className="metadata-form">
          <Form.Item name="summary" label="内容摘要"><TextArea rows={3} placeholder="文档的核心内容与适用范围" /></Form.Item>
          <div className="metadata-form-grid">
            <Form.Item name="time" label="时间"><Select mode="tags" tokenSeparators={[',', '，']} placeholder="发布日期、生效日期" /></Form.Item>
            <Form.Item name="version" label="版本"><Input placeholder="例如 V1.0、2026 修订版" /></Form.Item>
            <Form.Item name="subjects" label="主体信息"><Select mode="tags" tokenSeparators={[',', '，']} placeholder="适用对象、组织或产品" /></Form.Item>
            <Form.Item name="owners" label="负责人 / 责任部门"><Select mode="tags" tokenSeparators={[',', '，']} placeholder="负责人或维护部门" /></Form.Item>
          </div>
          <Form.Item name="keywords" label="便于检索的关键词"><Select mode="tags" tokenSeparators={[',', '，']} placeholder="输入后回车，可添加多个" /></Form.Item>
          <Form.Item name="possibleQuestions" label="可能被问到的问题"><TextArea rows={5} placeholder="每行一个问题，例如：该制度适用于哪些员工？" /></Form.Item>
        </Form>
        {metadataDocument?.metadata?.extractionMethod && <div className="metadata-footnote">抽取方式：{metadataDocument.metadata.extractionMethod === 'llm' ? `模型抽取${metadataDocument.metadata.model ? ` · ${metadataDocument.metadata.model}` : ''}` : metadataDocument.metadata.extractionMethod === 'manual' ? '人工维护' : '规则抽取兜底'}</div>}
      </Modal>
    </div>
  )
}
