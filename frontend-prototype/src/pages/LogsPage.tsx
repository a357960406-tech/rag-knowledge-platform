import { useEffect, useState } from 'react'
import {
  CheckCircleFilled,
  CloseCircleFilled,
  EyeOutlined,
  FilterOutlined,
  SearchOutlined,
} from '@ant-design/icons'
import { Alert, Button, Card, Collapse, Drawer, Input, Progress, Select, Space, Spin, Table, Tag, Timeline } from 'antd'
import { PageHeader } from '../components/PageHeader'
import { CollectCaseButton } from './EvaluationCases'
import { useApiRuntime } from '../hooks/useApi'
import type { RuntimeLog } from '../types'
import { useKnowledgeBases, useRuntimeLogs } from '../hooks/useApi'
import { getRequestLogDetail, type RequestLogDetail } from '../services/api'

const nodeDescriptions: Record<string, string> = {
  '流程开始': '接收本次输入并写入流程变量。',
  '知识库搜索': '解析引用变量后，在应用关联的知识库中检索并返回片段。',
  'AI 对话': '将解析后的提示词和系统提示词发送给应用配置的模型，并记录其返回内容和用量。',
  '文本拼接': '将模板中的变量替换为已执行节点的结果。',
  '导出文件': '解析文档标题和正文，生成 Word 文件并保存到服务器。',
  '指定回复': '解析回复模板并作为本次流程的最终输出。',
}

export function LogsPage() {
  const runtime = useApiRuntime()
  const [activeLog, setActiveLog] = useState<RuntimeLog | null>(null)
  const [detail, setDetail] = useState<RequestLogDetail | null>(null)
  const [detailError, setDetailError] = useState('')
  const [detailLoading, setDetailLoading] = useState(false)
  useEffect(() => {
    setDetail(null); setDetailError('')
    if (!activeLog || runtime.state !== 'online') return
    let active = true
    setDetailLoading(true)
    getRequestLogDetail(activeLog.id).then((value) => { if (active) setDetail(value) }).catch((error: unknown) => { if (active) setDetailError(error instanceof Error ? error.message : '详情读取失败') }).finally(() => { if (active) setDetailLoading(false) })
    return () => { active = false }
  }, [activeLog, runtime.state])
  const [query, setQuery] = useState('')
  const [status, setStatus] = useState<'all' | RuntimeLog['status']>('all')
  const [knowledgeBaseId, setKnowledgeBaseId] = useState('all')
  const { data: logs = [], isFetching } = useRuntimeLogs({ query, status, knowledgeBaseId })
  const { data: knowledgeBases = [] } = useKnowledgeBases()
  const totalTokens = logs.reduce((sum, item) => sum + item.tokens, 0)
  const avgDuration = logs.length ? logs.reduce((sum, item) => sum + item.duration, 0) / logs.length : 0
  const successCount = logs.filter((item) => item.status === 'success').length

  const columns = [
    { title: '时间', dataIndex: 'time', key: 'time', width: 110 },
    { title: '查询内容', dataIndex: 'query', key: 'query', ellipsis: true, render: (value: string, row: RuntimeLog) => <button className="query-link" onClick={() => setActiveLog(row)}>{value}</button> },
    { title: '知识库', dataIndex: 'knowledgeBase', key: 'knowledgeBase', width: 150 },
    { title: '模型', dataIndex: 'model', key: 'model', width: 140, render: (value: string) => <code className="model-id">{value}</code> },
    { title: 'Token', dataIndex: 'tokens', key: 'tokens', width: 100, render: (value: number) => value ? value.toLocaleString() : '—' },
    { title: '耗时', dataIndex: 'duration', key: 'duration', width: 90, render: (value: number) => `${value.toFixed(1)}s` },
    { title: '状态', dataIndex: 'status', key: 'status', width: 110, render: (value: RuntimeLog['status']) => value === 'success' ? <Tag className="status-tag status-ready" icon={<CheckCircleFilled />}>成功</Tag> : <Tag className="status-tag status-failed" icon={<CloseCircleFilled />}>失败</Tag> },
    { title: '', key: 'action', width: 60, render: (_: unknown, row: RuntimeLog) => <Button type="text" icon={<EyeOutlined />} onClick={() => setActiveLog(row)} /> },
  ]

  return (
    <div className="page-container logs-page">
      <PageHeader eyebrow="OBSERVABILITY" title="运行日志" description="监测问答请求、Token 消耗和各处理阶段耗时。"  />
      <div className="log-stat-grid">
        <Card bordered={false}><span>当前记录数</span><strong>{logs.length}</strong><small>按当前筛选条件统计</small></Card>
        <Card bordered={false}><span>Token 消耗</span><strong>{totalTokens.toLocaleString()}</strong><small>当前返回记录合计</small></Card>
        <Card bordered={false}><span>平均响应</span><strong>{logs.length ? `${avgDuration.toFixed(1)}s` : '—'}</strong><small>当前返回记录平均值</small></Card>
        <Card bordered={false}><span>成功率</span><strong>{logs.length ? `${(successCount / logs.length * 100).toFixed(1)}%` : '—'}</strong><small>{logs.length - successCount} 条失败记录</small></Card>
      </div>
      <Card bordered={false} className="panel-card log-table-card">
        <div className="log-filters"><Input value={query} onChange={(event) => setQuery(event.target.value)} prefix={<SearchOutlined />} placeholder="搜索查询内容或日志 ID" allowClear /><Select value={status} onChange={setStatus} suffixIcon={<FilterOutlined />} options={[{ value: 'all', label: '全部状态' }, { value: 'success', label: '成功' }, { value: 'failed', label: '失败' }]} /><Select value={knowledgeBaseId} onChange={setKnowledgeBaseId} options={[{ value: 'all', label: '全部知识库' }, ...knowledgeBases.map((item) => ({ value: item.id, label: item.name }))]} /></div>
        <Table rowKey="id" columns={columns} dataSource={logs} loading={isFetching} pagination={{ pageSize: 8, hideOnSinglePage: true }} />
      </Card>

      <Drawer title="请求详情" open={Boolean(activeLog)} onClose={() => setActiveLog(null)} width={520}>
        {activeLog && <div className="log-detail">
          <div className="log-id-row"><div><span>日志 ID</span><code>{activeLog.id}</code></div>{activeLog.status === 'success' ? <Tag className="status-tag status-ready" icon={<CheckCircleFilled />}>请求成功</Tag> : <Tag className="status-tag status-failed" icon={<CloseCircleFilled />}>请求失败</Tag>}</div>
          <section><label>查询内容</label><p className="query-content">{activeLog.query}</p></section>
          <section className="detail-grid"><div><label>知识库</label><strong>{activeLog.knowledgeBase}</strong></div><div><label>模型</label><strong>{activeLog.model}</strong></div><div><label>Token 消耗</label><strong>{activeLog.tokens.toLocaleString()}</strong></div><div><label>总耗时</label><strong>{activeLog.duration.toFixed(1)} 秒</strong></div></section>
          {detail?.details.workflow_events ? <section><label>工作流节点</label><Timeline items={detail.details.workflow_events.map((event)=>({color:event.status==='success'?'green':'red',children:<div className="trace-step"><div><strong>{event.node_name} · {event.type}</strong><span>{event.error || event.output || '无输出'}</span></div><b>{event.duration_ms} ms</b></div>}))} /></section> : <section><label>已记录的阶段耗时</label><p>检索 {activeLog.retrievalMs} ms · 重排 {activeLog.rerankMs} ms · 生成 {activeLog.generationMs} ms</p></section>}

          {!detail?.details.workflow_events && activeLog.duration > 0 && <section><label>耗时分布（按记录中的阶段耗时）</label><div className="duration-bars">{[['检索', activeLog.retrievalMs], ['重排', activeLog.rerankMs], ['生成', activeLog.generationMs]].map(([name, value]) => <span key={String(name)}>{name} <Progress percent={Math.min(100, Math.round(Number(value) / (activeLog.duration * 1000) * 100))} showInfo={false} strokeColor="#2980f0" /></span>)}</div></section>}
          {detailLoading && <Spin />}
          {detailError && <Alert type="error" showIcon message="日志详情读取失败" description={detailError} />}
          {detail && <section><label>输入、输出与执行上下文</label><p>Trace：{detail.trace_id} · 输入 {detail.prompt_tokens} / 输出 {detail.completion_tokens} Token{detail.token_estimated ? '（估算）' : ''}</p>{detail.error_message && <Alert type="error" showIcon message={detail.error_code || '执行失败'} description={detail.error_message} />}<Collapse items={[
            ...(detail.details.workflow_events ? [{key:'workflow',label:'工作流节点输入、输出与代码',children:<Collapse items={detail.details.workflow_events.map((event)=>({key:event.node_id,label:`${event.node_name} · ${event.status === 'success' ? '成功' : '失败'}`,children:<><p>{nodeDescriptions[event.type] ?? '该节点没有记录说明。'}</p><pre style={{whiteSpace:'pre-wrap',wordBreak:'break-word'}}>{JSON.stringify(event,null,2)}</pre><Collapse items={[{key:'code',label:'执行器代码快照与说明',children:<><p>以下是本次运行时的完整流程执行器源码；根据节点类型选择对应分支执行。</p>{detail.details.workflow_executor_code ? <><small>SHA-256：{detail.details.workflow_executor_code_sha256}</small><pre style={{whiteSpace:'pre-wrap',wordBreak:'break-word'}}>{detail.details.workflow_executor_code}</pre></> : <p>本次未记录代码快照。</p>}</>}]} /></>}))} />}] : []),
            {key:'output',label:'本次输出',children:<pre style={{whiteSpace:'pre-wrap',wordBreak:'break-word'}}>{detail.answer || '本次未产生回答'}</pre>},
            {key:'retrieval',label:`知识召回 · ${detail.details.trace?.retrieved.length ?? '未记录'} 条`,children:detail.details.trace ? <pre style={{whiteSpace:'pre-wrap',wordBreak:'break-word'}}>{JSON.stringify(detail.details.trace.retrieved,null,2)}</pre> : '历史日志未记录候选片段'},
            {key:'rerank',label:'重排与上下文选择',children:detail.details.trace ? <><p>{detail.details.trace.rerank_requested ? detail.details.trace.rerank_fallback ? '重排失败，使用召回顺序' : '重排已请求' : '未启用重排'}</p>{detail.details.trace.rerank_error && <Alert type="warning" message={detail.details.trace.rerank_error} />}<pre style={{whiteSpace:'pre-wrap',wordBreak:'break-word'}}>{JSON.stringify({重排结果:detail.details.trace.reranked,最终上下文:detail.details.trace.selected},null,2)}</pre></> : '历史日志未记录重排与上下文'},
            {key:'model',label:'模型请求与原始输出',children:detail.details.trace ? <pre style={{whiteSpace:'pre-wrap',wordBreak:'break-word'}}>{JSON.stringify({消息:detail.details.trace.messages,原始输出:detail.details.trace.model_output ?? '未调用模型或未记录'},null,2)}</pre> : '历史日志未记录模型上下文'},
          ]}/><p className="prototype-help">当前链路没有记录 ReAct 计划或 Skill 调用；模型未提供的内部推理无法展示。历史记录可能缺少执行器代码快照。</p></section>}
          <Space><CollectCaseButton record={{id:activeLog.id,input:activeLog.query,output:detail?.answer ?? undefined,source:runtime.state === 'online' ? '现有日志' : '示例',time:activeLog.time}} /><Button onClick={() => void navigator.clipboard.writeText(activeLog.id)}>复制日志 ID</Button></Space>
        </div>}
      </Drawer>
    </div>
  )
}
