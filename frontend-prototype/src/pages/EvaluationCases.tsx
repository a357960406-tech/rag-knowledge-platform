import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Card, Form, Input, Modal, Popconfirm, Radio, Select, Space, Table, Tag, message } from 'antd'
import { evaluationCasesApi, type EvaluationCaseRecord } from '../services/api'
import { EvaluationRuns } from './EvaluationRuns'

export type CaseSource = { id: string; input: string; output?: string; app?: string; source: '示例' | '现有日志'; time: string }
type Values = { kind: 'Good Case' | 'Bad Case'; note?: string; expected?: string }
const eventName = 'zhihui-server-case-updated'

export function CollectCaseButton({ record, existing }: { record: CaseSource; existing?: EvaluationCaseRecord }) {
  const [open, setOpen] = useState(false)
  const [saving, setSaving] = useState(false)
  const [form] = Form.useForm<Values>()
  const [toast, holder] = message.useMessage()
  const submit = async () => {
    try {
      const values = await form.validateFields()
      setSaving(true)
      await evaluationCasesApi.save({ log_id: record.id, kind: values.kind, note: values.note?.trim() ?? '', expected: values.expected?.trim() ?? '' })
      window.dispatchEvent(new Event(eventName))
      setOpen(false)
      toast.success('Case 已保存到评测集')
    } catch (error) {
      if (error instanceof Error) toast.error(`保存失败：${error.message}`)
    } finally { setSaving(false) }
  }
  return <>{holder}<Button size="small" disabled={record.source === '示例'} title={record.source === '示例' ? '示例数据不能作为线上 Case 收集' : undefined} onClick={async () => {
    try {
      const saved = existing ?? (await evaluationCasesApi.list()).find((item) => item.log_id === record.id)
      form.setFieldsValue(saved ?? { kind: 'Good Case', note: '', expected: '' })
      setOpen(true)
    } catch (error) { toast.error(`无法读取评测集：${error instanceof Error ? error.message : '请求失败'}`) }
  }}>{existing ? '编辑' : '加入评测集'}</Button><Modal title="回流到评测集" open={open} onCancel={() => setOpen(false)} onOk={() => void submit()} confirmLoading={saving} okText="保存 Case" cancelText="取消"><p className="case-note">保存到服务器，同一条日志再次保存会更新已有 Case。</p><div className="case-source"><strong>用户输入</strong><p>{record.input}</p><strong>原始输出</strong><p>{existing?.answer ?? record.output ?? '保存时从原始日志读取'}</p><small>日志 ID · {record.id}</small></div><Form layout="vertical" form={form} initialValues={{kind:'Good Case'}}><Form.Item name="kind" label="Case 类型" rules={[{required:true}]}><Radio.Group options={['Good Case','Bad Case']} optionType="button" /></Form.Item><Form.Item name="note" label="人工备注"><Input.TextArea rows={2} placeholder="记录判断原因、问题表现或优点" /></Form.Item><Form.Item name="expected" label="期望答案 / 评测标准"><Input.TextArea rows={3} placeholder="填写希望系统给出的答案或评判要求" /></Form.Item></Form></Modal></>
}

export function EvaluationCases() {
  const [items, setItems] = useState<EvaluationCaseRecord[]>([])
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [filter, setFilter] = useState('全部')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<EvaluationCaseRecord | null>(null)
  const [toast, holder] = message.useMessage()
  const refresh = useCallback(async () => { try { setLoading(true); setItems(await evaluationCasesApi.list()); setError('') } catch (e) { setError(e instanceof Error ? e.message : '无法读取评测集') } finally { setLoading(false) } }, [])
  useEffect(() => { void refresh(); const sync = () => void refresh(); window.addEventListener(eventName, sync); return () => window.removeEventListener(eventName, sync) }, [refresh])
  const visible = items.filter((item) => (filter === '全部' || item.kind === filter) && `${item.query} ${item.answer ?? ''} ${item.note} ${item.log_id}`.toLowerCase().includes(query.trim().toLowerCase()))
  const source = (row: EvaluationCaseRecord): CaseSource => ({ id: row.log_id, input: row.query, output: row.answer ?? undefined, source: '现有日志', time: row.created_at })
  return <>{holder}<div className="observe-title"><div><h2>评测集</h2><p>从线上日志手动汇总 Good Case 和 Bad Case。</p></div><Tag color="blue">服务器保存</Tag></div>{error && <Alert type="error" showIcon message="评测集读取失败" description={error} action={<Button onClick={() => void refresh()}>重试</Button>} />}<div className="case-note">从「现有运行日志」的请求详情收集；保存用户输入及原始输出快照。旧版浏览器本地原型数据仍保留在原浏览器中，未自动迁移。</div><div className="case-metrics"><div><span>全部 Case</span><strong>{items.length}</strong></div><div><span>Good Case</span><strong>{items.filter((item) => item.kind === 'Good Case').length}</strong></div><div><span>Bad Case</span><strong>{items.filter((item) => item.kind === 'Bad Case').length}</strong></div></div><Card className="observe-table-card"><div className="observe-filters"><Input placeholder="搜索问题、备注或来源 ID" value={query} onChange={(e) => setQuery(e.target.value)} allowClear/><Select aria-label="Case 类型筛选" value={filter} onChange={setFilter} options={['全部','Good Case','Bad Case'].map((value) => ({value,label:value}))}/></div><Table rowKey="id" dataSource={visible} loading={loading} pagination={{pageSize:8,hideOnSinglePage:true}} scroll={{x:750}} columns={[{title:'用户输入',render:(_,row)=><Button type="link" onClick={()=>setSelected(row)}>{row.query}</Button>},{title:'类型',render:(_,row)=><Tag color={row.kind==='Good Case'?'green':'orange'}>{row.kind}</Tag>},{title:'来源',render:(_,row)=><span>现有日志 · {row.log_id}</span>},{title:'备注',dataIndex:'note',render:(value:string)=>value||'—'},{title:'收集时间',render:(_,row)=>new Date(row.created_at).toLocaleString('zh-CN')},{title:'操作',render:(_,row)=><Space><CollectCaseButton record={source(row)} existing={row}/><Popconfirm title="移除这个 Case？" description="从服务器评测集中移除，不删除原始日志。" onConfirm={async()=>{try { await evaluationCasesApi.remove(row.id); await refresh() } catch(e) {toast.error(e instanceof Error ? e.message : '移除失败')} }}><Button danger type="link">移除</Button></Popconfirm></Space>}]} /></Card><EvaluationRuns cases={items} /><Modal title="Case 详情" open={Boolean(selected)} onCancel={()=>setSelected(null)} footer={<Button onClick={()=>setSelected(null)}>关闭</Button>}>{selected&&<div className="case-source"><Tag color={selected.kind==='Good Case'?'green':'orange'}>{selected.kind}</Tag><strong>用户输入</strong><p>{selected.query}</p><strong>原始输出</strong><p>{selected.answer||'原始日志未记录输出'}</p><strong>期望答案 / 评测标准</strong><p>{selected.expected||'未填写'}</p><strong>人工备注</strong><p>{selected.note||'未填写'}</p><small>日志 ID · {selected.log_id} · Trace {selected.trace_id}</small></div>}</Modal></>
}
