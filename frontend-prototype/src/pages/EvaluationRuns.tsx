import { useCallback, useEffect, useState } from 'react'
import { Alert, Button, Card, Modal, Select, Space, Table, Tag, message } from 'antd'
import { useAgents } from '../hooks/useApi'
import { evaluationRunsApi, type EvaluationCaseRecord, type EvaluationRun, type EvaluationRunResult } from '../services/api'

const statusLabels: Record<EvaluationRunResult['status'], [string, string]> = { passed: ['通过', 'green'], failed: ['未通过', 'red'], unjudged: ['待人工判断', 'blue'], error: ['执行失败', 'orange'] }

export function EvaluationRuns({ cases }: { cases: EvaluationCaseRecord[] }) {
  const { data: agents = [] } = useAgents()
  const [agentId, setAgentId] = useState<string>()
  const [caseIds, setCaseIds] = useState<string[]>([])
  const [runs, setRuns] = useState<EvaluationRun[]>([])
  const [selected, setSelected] = useState<EvaluationRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [toast, holder] = message.useMessage()
  const load = useCallback(async () => { try { setRuns(await evaluationRunsApi.list()); setError('') } catch (e) { setError(e instanceof Error ? e.message : '评测记录加载失败') } }, [])
  useEffect(() => { void load() }, [load])
  const run = async () => {
    if (!agentId || !caseIds.length) return
    setBusy(true)
    try {
      const result = await evaluationRunsApi.run(agentId, caseIds)
      setSelected(result)
      await load()
      toast.success('评测执行完成')
    } catch (e) { toast.error(e instanceof Error ? e.message : '评测请求失败，请查看评测历史') } finally { setBusy(false) }
  }
  return <>{holder}<Card title="运行评测" className="insights-gap"><p>选择知识问答应用或报告工作流与最多 10 条 Case，逐条执行草稿配置。模型节点会调用配置的服务并产生相应消耗。</p><p className="prototype-help">判定规则：回答包含 Case 的完整「期望答案 / 评测标准」文本即通过；未填写时只运行并标记为待人工判断。此规则不判断语义正确性。</p><Space wrap><Select aria-label="选择评测应用" placeholder="选择应用" style={{minWidth: 220}} value={agentId} onChange={setAgentId} options={agents.filter((agent) => agent.enabled && ['knowledge_qa','report_writer'].includes(agent.applicationType)).map((agent) => ({value:agent.id,label:agent.name}))}/><Select aria-label="选择评测 Case" mode="multiple" placeholder="选择 Case，最多 10 条" maxCount={10} style={{minWidth: 320}} value={caseIds} onChange={setCaseIds} options={cases.map((item)=>({value:item.id,label:`${item.kind} · ${item.query}`}))}/><Button type="primary" loading={busy} disabled={!agentId || !caseIds.length} onClick={() => void run()}>运行评测</Button></Space></Card>
  <Card title="评测历史" className="insights-gap">{error && <Alert type="error" showIcon message={error} action={<Button onClick={()=>void load()}>重试</Button>} />}<Table rowKey="id" dataSource={runs} pagination={{pageSize:5,hideOnSinglePage:true}} columns={[{title:'时间',render:(_,row)=>new Date(row.created_at).toLocaleString('zh-CN')},{title:'应用',dataIndex:'agent_name'},{title:'状态',render:(_,row)=><Tag color={row.status==='completed'?'green':'orange'}>{row.status==='completed'?'已完成':'执行中或已中断'}</Tag>},{title:'结果',render:(_,row)=>`${row.results.filter((item)=>item.status==='passed').length} 通过 / ${row.results.length} 条已执行`},{title:'操作',render:(_,row)=><Button type="link" onClick={()=>setSelected(row)}>查看结果</Button>}]} /></Card>
  <Modal title={`评测结果 · ${selected?.agent_name ?? ''}`} open={Boolean(selected)} onCancel={()=>setSelected(null)} footer={<Button onClick={()=>setSelected(null)}>关闭</Button>} width={850}>{selected?.results.map((result)=><Card key={result.case_id} size="small" style={{marginBottom:12}} title={<Space><Tag color={statusLabels[result.status][1]}>{statusLabels[result.status][0]}</Tag><span>{result.query}</span></Space>}><p><strong>期望包含：</strong>{result.expected || '未填写'}</p><p><strong>原始回答：</strong>{result.original_answer || '原日志未记录'}</p><p><strong>本次回答：</strong>{result.answer || result.error || '无'}</p><p><strong>引用：</strong>{result.citations?.map((citation)=>citation.file).join('、') || '无'}</p><small>Trace：{result.trace_id}</small></Card>)}</Modal></>
}
