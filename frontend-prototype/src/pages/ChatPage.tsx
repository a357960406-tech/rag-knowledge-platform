import { useEffect, useMemo, useRef, useState } from 'react'
import {
  ArrowUpOutlined,
  CheckOutlined,
  CopyOutlined,
  FileTextOutlined,
  FolderOutlined,
  LinkOutlined,
  MessageOutlined,
  PlusOutlined,
  SearchOutlined,
  SendOutlined,
  StopOutlined,
} from '@ant-design/icons'
import { Alert, Avatar, Button, Checkbox, Drawer, Empty, Input, Popover, Space, Spin, Tag, Tooltip, message } from 'antd'
import type { ChatMessage, Citation, Role } from '../types'
import { useAgents, useChatHistory, useKnowledgeBases, useSendChatMessage } from '../hooks/useApi'
import { api, applicationVersionsApi, conversationApi, type ApplicationVersion, type ConversationRecord } from '../services/api'
import { WorkflowChatPage } from './WorkflowChatPage'

const { TextArea } = Input

const suggestedQuestions = [
  '产品私有化部署需要哪些组件？',
  '员工出差报销标准是什么？',
  '客户投诉如何升级处理？',
]
const welcome: ChatMessage = { id: 'welcome', role: 'assistant', content: '你好，我是企业知识助手。请输入业务问题，我会基于所选知识库回答。' }
function browserSessionId() {
  const key = 'zhihui-browser-session-id'
  let id = localStorage.getItem(key)
  if (!id) { id = crypto.randomUUID(); localStorage.setItem(key, id) }
  return id
}

export function ChatPage({ role, agentId, usePublished = false }: { role: Role; agentId?: string; usePublished?: boolean }) {
  const [messages, setMessages] = useState<ChatMessage[]>([welcome])
  const [sessionId] = useState(browserSessionId)
  const [conversationId, setConversationId] = useState<string>()
  const [conversations, setConversations] = useState<ConversationRecord[]>([])
  const [historySearch, setHistorySearch] = useState('')
  const [creating, setCreating] = useState(false)
  const [published, setPublished] = useState<ApplicationVersion | null>(null)
  const [query, setQuery] = useState('')
  const [selectedKbs, setSelectedKbs] = useState<string[]>([])
  const [activeCitation, setActiveCitation] = useState<Citation | null>(null)
  const [sourceOpen, setSourceOpen] = useState(true)
  const [toast, contextHolder] = message.useMessage()
  const chatEndRef = useRef<HTMLDivElement>(null)
  const { data: knowledgeBases = [] } = useKnowledgeBases()
  const { data: agents = [] } = useAgents()
  const activeAgent = agents.find((item) => item.id === agentId)
  const publishedNumber = usePublished ? activeAgent?.publishedVersion ?? undefined : undefined
  const { data: history = [], isSuccess: historyLoaded, isError: historyError, isFetching: historyLoading } = useChatHistory(conversationId)
  const sendChatMessage = useSendChatMessage()
  const answering = sendChatMessage.isPending || creating

  const refreshConversations = async () => {
    if (usePublished && !publishedNumber) return
    try { setConversations((await conversationApi.list(sessionId, agentId, publishedNumber)).items) }
    catch (error) { toast.error(error instanceof Error ? error.message : '会话列表读取失败') }
  }
  useEffect(() => { setConversationId(undefined); setMessages([welcome]); setActiveCitation(null); setConversations([]); void refreshConversations() }, [agentId, usePublished, publishedNumber])
  useEffect(() => {
    setPublished(null)
    if (!usePublished || !agentId || !publishedNumber) return
    let active = true
    applicationVersionsApi.list(agentId).then((versions) => { if (active) setPublished(versions.find((version)=>version.version_number === publishedNumber) ?? null) }).catch((error: unknown) => { if (active) toast.error(error instanceof Error ? error.message : '发布版本读取失败') })
    return () => { active = false }
  }, [agentId, usePublished, publishedNumber])

  useEffect(() => {
    if (conversationId && !messages.length && historyLoaded) {
      const loaded = history.length ? history : [welcome]
      setMessages(loaded)
      setActiveCitation(loaded.flatMap((item) => item.citations ?? [])[0] ?? null)
    }
  }, [history, historyLoaded, messages.length])

  useEffect(() => {
    if (!knowledgeBases.length) return
    setSelectedKbs((current) => {
      const available = current.filter((id) => knowledgeBases.some((item) => item.id === id))
      if (usePublished) return published?.config.knowledge_base_ids ?? []
      if (activeAgent?.knowledgeBaseIds.length) return activeAgent.knowledgeBaseIds
      const preferred = knowledgeBases.find((item) => item.name.includes('产品')) ?? knowledgeBases[0]
      return available.length ? available : [preferred.id]
    })
  }, [activeAgent, knowledgeBases, usePublished, published])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, answering])

  const selectedNames = useMemo(() => knowledgeBases.filter((kb) => selectedKbs.includes(kb.id)).map((kb) => kb.name), [selectedKbs])

  const availableCitations = useMemo(() => {
    const seen = new Set<string>()
    return messages.flatMap((item) => item.citations ?? []).filter((item) => {
      const key = item.chunkId ?? `${item.documentId ?? item.file}:${item.excerpt}`
      if (seen.has(key)) return false
      seen.add(key)
      return true
    })
  }, [messages])

  const sendMessage = async (preset?: string) => {
    const content = (preset ?? query).trim()
    if (!content || answering) return
    if (agentId && !activeAgent) { toast.error('应用信息尚未加载，请稍后重试'); return }
    if (usePublished && !published) { toast.error('发布版本尚未加载，请稍后重试'); return }
    setMessages((items) => [...items, { id: crypto.randomUUID(), role: 'user', content }])
    setQuery('')
    let activeId = conversationId
    if (!activeId) {
      setCreating(true)
      try { const created = await conversationApi.create(sessionId, agentId, selectedKbs, content.slice(0, 40), publishedNumber); activeId = created.id; setConversationId(created.id); await refreshConversations() }
      catch (error) { toast.error(error instanceof Error ? error.message : '创建会话失败'); setCreating(false); return }
      setCreating(false)
    }
    sendChatMessage.mutate({ agentId, usePublished, conversationId: activeId, query: content, knowledgeBaseIds: selectedKbs }, {
      onSuccess: ({ message: answer }) => {
        setMessages((items) => [...items, answer])
        setActiveCitation(answer.citations?.[0] ?? null)
        setSourceOpen(Boolean(answer.citations?.length))
        void refreshConversations()
      },
      onError: (error) => toast.error(error instanceof Error ? error.message : '发送失败，请稍后重试'),
    })
  }

  const sourcePanel = (
    <aside className={`source-panel ${sourceOpen ? 'is-open' : ''}`}>
      <div className="source-header">
        <div><strong>答案来源</strong><span>{activeCitation ? `命中 ${availableCitations.length} 个知识片段` : '点击引用查看原文'}</span></div>
        <Button type="text" icon={<StopOutlined rotate={45} />} onClick={() => setSourceOpen(false)} aria-label="关闭来源" />
      </div>
      {activeCitation ? (
        <div className="source-content">
          <div className="source-file-card">
            <div className={`file-type-icon type-${activeCitation.type.toLowerCase()}`}><FileTextOutlined /></div>
            <div><strong>{activeCitation.file}</strong><span>{activeCitation.knowledgeBase} · {activeCitation.type}</span></div>
          </div>
          <div className="score-row"><span>排序分数</span><strong>{activeCitation.score.toFixed(4)}</strong></div>
          <div className="source-excerpt"><div className="excerpt-label"><span>命中片段</span><Button size="small" icon={<CopyOutlined />} onClick={() => void navigator.clipboard.writeText(activeCitation.excerpt).then(()=>toast.success('片段已复制')).catch(()=>toast.error('复制失败'))}>复制</Button></div><p>{activeCitation.excerpt}</p></div>
          <div className="source-meta"><span>知识片段 #{activeCitation.id}</span><span>分数 {activeCitation.score.toFixed(4)}</span></div>
          <Button
            block
            icon={<LinkOutlined />}
            disabled={!activeCitation.documentId}
            onClick={() => activeCitation.documentId && window.open(api.documentContentUrl(activeCitation.documentId), '_blank', 'noopener,noreferrer')}
          >打开原文件</Button>
          <div className="other-sources"><strong>其他来源</strong>{availableCitations.filter((item) => item !== activeCitation).map((item,index) => <button key={item.chunkId ?? `${item.file}-${index}`} onClick={() => setActiveCitation(item)}><FileTextOutlined /><span>{item.file}<small>分数 {item.score.toFixed(4)}</small></span><ArrowUpOutlined rotate={90} /></button>)}</div>
        </div>
      ) : <Empty image={Empty.PRESENTED_IMAGE_SIMPLE} description="选择一条引用" />}
    </aside>
  )

  const kbSelector = (
    <div className="kb-selector-popover">
      <div className="popover-title"><strong>选择知识库</strong><span>可多选，回答将综合检索</span></div>
      <Input prefix={<SearchOutlined />} placeholder="搜索知识库" />
      <Checkbox.Group value={selectedKbs} onChange={(values) => setSelectedKbs(values as string[])}>
        {knowledgeBases.map((kb) => <Checkbox key={kb.id} value={kb.id}><span className="kb-check"><i style={{ background: kb.color }}>{kb.icon}</i><span><strong>{kb.name}</strong><small>{kb.documentCount} 份文档</small></span></span></Checkbox>)}
      </Checkbox.Group>
    </div>
  )

  if (usePublished && published?.config.workflow) return <WorkflowChatPage version={published} sessionId={sessionId} />

  return (
    <div className="chat-workspace">
      {contextHolder}
      <aside className="conversation-sidebar">
        <Button type="primary" icon={<PlusOutlined />} block disabled={answering} onClick={() => { setConversationId(undefined); setMessages([welcome]); setActiveCitation(null) }}>新建对话</Button>
        <Input prefix={<SearchOutlined />} placeholder="搜索历史对话" value={historySearch} onChange={(event)=>setHistorySearch(event.target.value)} allowClear />
        <div className="conversation-group"><span>本浏览器的对话</span>{conversations.filter((item)=>item.title.toLowerCase().includes(historySearch.trim().toLowerCase())).map((item)=><button key={item.id} className={item.id === conversationId ? 'active' : ''} disabled={answering} onClick={()=>{setMessages([]);setConversationId(item.id);setActiveCitation(null)}}><MessageOutlined /><div><strong>{item.title}</strong><small>{new Date(item.updated_at).toLocaleString('zh-CN')}</small></div></button>)}{!conversations.length && <span>暂无对话</span>}</div>
      </aside>

      <main className="chat-main">
        <div className="chat-toolbar">
          <div><strong>{published?.config.name ?? activeAgent?.name ?? '通用知识问答'}</strong><span>{usePublished ? `线上版本 v${publishedNumber ?? '—'}` : activeAgent ? 'Agent 调试 · 草稿' : '自动保存'}</span></div>
          <Space>
            {!sourceOpen && <Button icon={<FileTextOutlined />} onClick={() => setSourceOpen(true)}>答案来源</Button>}
          </Space>
        </div>

        <div className="message-scroller">
          <div className="message-list">
            {historyLoading && <Spin />}{historyError && <Alert type="error" showIcon message="会话历史读取失败，请检查服务连接。" />}
            <div className="selected-context">{activeAgent ? <Button icon={<FolderOutlined />} disabled>{`已绑定 ${selectedNames.length} 个知识库`}</Button> : <Popover content={kbSelector} trigger="click" placement="bottomLeft"><Button icon={<FolderOutlined />}>{selectedNames.length ? `已选择 ${selectedNames.length} 个知识库` : '选择知识库'} <ArrowUpOutlined rotate={180} /></Button></Popover>}<span>{activeAgent ? `由 ${activeAgent.name} 绑定：` : ''}{selectedNames.join('、') || '未选择知识库'}</span></div>
            {messages.map((item) => (
              <div key={item.id} className={`message-row ${item.role}`}>
                <Avatar className={item.role === 'assistant' ? 'assistant-avatar' : 'user-avatar'}>{item.role === 'assistant' ? '知' : role === 'admin' ? '管' : role === 'manager' ? '库' : '我'}</Avatar>
                <div className="message-body">
                  <div className="message-bubble">{item.content.split('\n').map((line, index) => line ? <p key={index}>{line}</p> : <br key={index} />)}</div>
                  {item.citations && <div className="citation-list">{item.citations.map((citation) => <button key={citation.id} onClick={() => { setActiveCitation(citation); setSourceOpen(true) }} className={activeCitation === citation ? 'active' : ''}><span>{citation.id}</span><FileTextOutlined />{citation.file}</button>)}</div>}
                  {item.role === 'assistant' && item.meta && <div className="message-meta"><span>{item.meta}</span><Tooltip title="复制"><Button type="text" size="small" icon={<CopyOutlined />} onClick={() => void navigator.clipboard.writeText(item.content).then(()=>toast.success('回答已复制')).catch(()=>toast.error('复制失败'))} /></Tooltip></div>}
                </div>
              </div>
            ))}
            {answering && <div className="message-row assistant"><Avatar className="assistant-avatar">知</Avatar><div className="thinking"><Spin size="small" /><span>正在检索知识并生成回答…</span><div><i /><i /><i /></div></div></div>}
            {messages.length === 1 && <div className="suggested"><span>你可以这样问</span>{suggestedQuestions.map((item) => <button key={item} onClick={() => sendMessage(item)}>{item}<SendOutlined /></button>)}</div>}
            <div ref={chatEndRef} />
          </div>
        </div>

        <div className="composer-wrap">
          <div className="composer">
            <TextArea value={query} onChange={(event) => setQuery(event.target.value)} onPressEnter={(event) => { if (!event.shiftKey) { event.preventDefault(); sendMessage() } }} autoSize={{ minRows: 2, maxRows: 5 }} placeholder="输入你的问题，Enter 发送，Shift + Enter 换行" />
            <div className="composer-footer"><div><Tag>RAG 标准模式</Tag><span>回答将附带原文件引用</span></div><Button type="primary" shape="circle" icon={<SendOutlined />} disabled={!query.trim()} loading={answering} onClick={() => sendMessage()} aria-label="发送问题" /></div>
          </div>
          <span className="ai-disclaimer">回答由 AI 基于企业知识生成，请结合原始资料核验关键信息</span>
        </div>
      </main>

      {sourcePanel}
      <Drawer open={false} />
    </div>
  )
}
