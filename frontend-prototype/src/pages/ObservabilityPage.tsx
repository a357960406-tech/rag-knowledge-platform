import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { ApiOutlined, BarChartOutlined, DatabaseOutlined, FileTextOutlined, MessageOutlined, RobotOutlined } from '@ant-design/icons'
import { Alert, Button, Card, Drawer, Empty, Progress, Table, Tag } from 'antd'
import { PageHeader } from '../components/PageHeader'
import { observationApi, type ObservationTask, type ObservationUsage } from '../services/api'
import { useKnowledgeBases } from '../hooks/useApi'
import { LogsPage } from './LogsPage'
import { EvaluationCases } from './EvaluationCases'
import { readDemoActivity } from '../services/demoActivity'

export type ObservationSection = 'overview' | 'builds' | 'runs' | 'conversations' | 'cost' | 'cases' | 'legacy' | 'activity-demo'
type Section = ObservationSection
const nav: {key: Section; label: string; icon: ReactNode}[] = [ {key:'overview',label:'总览',icon:<BarChartOutlined />},{key:'builds',label:'知识库构建',icon:<DatabaseOutlined />},{key:'runs',label:'Agent 调用',icon:<RobotOutlined />},{key:'conversations',label:'对话日志',icon:<MessageOutlined />},{key:'activity-demo',label:'操作记录（模拟）',icon:<FileTextOutlined />},{key:'cost',label:'计费消耗',icon:<ApiOutlined />},{key:'cases',label:'评测集',icon:<FileTextOutlined />},{key:'legacy',label:'现有运行日志',icon:<FileTextOutlined />} ]
const statusText: Record<string, string> = {pending:'等待中',running:'运行中',succeeded:'成功',failed:'失败',cancelled:'已取消'}
const stageText: Record<string, string> = {parsing:'解析',chunking:'切块',indexing:'索引',completed:'完成'}
export function ObservabilityPage({ initialSection = 'overview' }: { initialSection?: ObservationSection }) {
  const [section,setSection] = useState<Section>(initialSection)
  const [tasks,setTasks] = useState<ObservationTask[]>([])
  const [usage,setUsage] = useState<ObservationUsage[]>([])
  const [taskTotal,setTaskTotal] = useState(0)
  const [usageTotal,setUsageTotal] = useState(0)
  const [error,setError] = useState('')
  const [loading,setLoading] = useState(false)
  const [selected,setSelected] = useState<ObservationTask | null>(null)
  const {data: knowledgeBases = []} = useKnowledgeBases()
  const names = new Map(knowledgeBases.map((item)=>[item.id,item.name]))
  const load = async () => { setLoading(true); try {const [t,u] = await Promise.all([observationApi.tasks(),observationApi.usage()]); setTasks(t.items.filter((item)=>item.task_type !== 'model_test')); setTaskTotal(t.total); setUsage(u.items); setUsageTotal(u.total); setError('')} catch(e) {setError(e instanceof Error?e.message:'数据读取失败')} finally {setLoading(false)} }
  useEffect(()=>{if (section === 'overview' || section === 'builds' || section === 'cost') void load()},[section])
  const tokenSum = usage.reduce((sum,row)=>sum + row.total_tokens,0)
  return <div className="page-container observe-page"><PageHeader eyebrow="OBSERVABILITY" title="可观测中心" description="追踪知识构建、应用调用、对话和模型用量。" /><div className="observe-layout"><aside className="observe-nav">{nav.map((item)=><button key={item.key} className={section===item.key?'active':''} onClick={()=>setSection(item.key)}>{item.icon}{item.label}</button>)}</aside><main className="observe-main">
    {section === 'activity-demo' ? <><h2>操作记录（模拟）</h2><Alert type="warning" showIcon message="仅供演示，不是真实审计日志" description="记录当前浏览器标签页中的模拟人员切换、系统角色切换和侧栏页面访问；身份未认证，不记录登录、文档操作或问答内容。记录仅保存在本标签页，最多 200 条，关闭标签页后可能丢失。" /><Card className="observe-table-card"><Table rowKey="id" dataSource={readDemoActivity()} pagination={{pageSize:10}} scroll={{x:700}} columns={[{title:'时间',dataIndex:'time',render:(value:string)=>new Date(value).toLocaleString('zh-CN')},{title:'模拟人员',dataIndex:'operator'},{title:'所选系统角色',dataIndex:'role'},{title:'操作',dataIndex:'action'},{title:'目标',dataIndex:'target'}]} /></Card></> : section === 'cases' ? <EvaluationCases /> : ['runs','conversations','legacy'].includes(section) ? <><Alert type="info" showIcon message="展示已记录的问答请求；点击问题可查看输入、输出和已采集的执行上下文。" /><LogsPage /></> : <><div className="observe-title"><div><h2>{section === 'overview' ? '全链路概览' : section === 'builds' ? '知识库构建' : '计费消耗'}</h2><p>{section === 'overview' ? '查看已记录的构建任务和问答请求。' : section === 'builds' ? '查看文档处理任务、当前阶段与异常。' : '查看问答请求的模型用量。'}</p></div><Button onClick={()=>void load()} loading={loading}>刷新</Button></div>
    {error && <Alert type="error" showIcon message="数据读取失败" description={error} />}
    {section === 'overview' && <><div className="observe-metrics"><button className="observe-metric" onClick={()=>setSection('builds')}><span>构建记录<strong>{tasks.length}</strong><small>最近 200 条任务中的构建记录</small></span></button><button className="observe-metric" onClick={()=>setSection('runs')}><span>问答请求<strong>{usageTotal}</strong><small>所有请求总数</small></span></button><button className="observe-metric" onClick={()=>setSection('cost')}><span>Token 消耗<strong>{tokenSum.toLocaleString()}</strong><small>最近 {usage.length} 条问答请求</small></span></button><button className="observe-metric" onClick={()=>setSection('cost')}><span>费用<strong>未知</strong><small>尚未接入供应商账单</small></span></button></div><Card title="数据范围"><p>当前记录来自知识库任务及问答日志；工具、Skill、工作流与供应商账单尚未接入采集。</p></Card></>}
    {section === 'builds' && <Card className="observe-table-card"><p className="prototype-help">最近 200 条任务中显示文档导入、重处理和索引任务；总任务数 {taskTotal}（含模型测试）。历史阶段明细未采集。</p><Table rowKey="id" dataSource={tasks} loading={loading} pagination={{pageSize:10}} scroll={{x:800}} columns={[{title:'文件 / 任务',render:(_,row)=><Button type="link" onClick={()=>setSelected(row)}>{String(row.payload.filename ?? row.id)}</Button>},{title:'知识库',render:(_,row)=>row.knowledge_base_id ? names.get(row.knowledge_base_id) ?? row.knowledge_base_id : '—'},{title:'类型',dataIndex:'task_type'},{title:'状态',render:(_,row)=><Tag color={row.status==='failed'?'red':row.status==='succeeded'?'green':'blue'}>{statusText[row.status] ?? row.status}</Tag>},{title:'当前阶段',render:(_,row)=>stageText[row.stage ?? ''] ?? row.stage ?? '—'},{title:'进度',render:(_,row)=><Progress percent={row.progress} size="small" />},{title:'创建时间',render:(_,row)=>new Date(row.created_at).toLocaleString('zh-CN')}]} /></Card>}
    {section === 'cost' && <><Alert type="info" showIcon message="费用未知：尚未接入计价与供应商账单。下表仅包含问答请求的 Token，不包含 Embedding、Rerank 或 OCR 消耗。" /><Card className="observe-table-card"><p>最近 {usage.length} 条 / 共 {usageTotal} 条请求 · 合计 {tokenSum.toLocaleString()} Token</p><Table rowKey="id" dataSource={usage} loading={loading} pagination={{pageSize:10}} scroll={{x:750}} columns={[{title:'时间',render:(_,row)=>new Date(row.created_at).toLocaleString('zh-CN')},{title:'服务商',dataIndex:'provider',render:(value:string|null)=>value||'—'},{title:'模型',dataIndex:'model_name',render:(value:string|null)=>value||'—'},{title:'输入 Token',dataIndex:'prompt_tokens'},{title:'输出 Token',dataIndex:'completion_tokens'},{title:'总 Token',render:(_,row)=>`${row.total_tokens}${row.token_estimated?'（估算）':''}`},{title:'费用',render:()=> '未知'}]} /></Card></>}
    </>}
  </main></div><Drawer title="知识构建任务" width={600} open={Boolean(selected)} onClose={()=>setSelected(null)}>{selected ? <><h3>{String(selected.payload.filename ?? selected.id)}</h3><p>任务 ID：{selected.id}</p><p>类型：{selected.task_type} · 状态：{statusText[selected.status] ?? selected.status}</p><p>当前阶段：{stageText[selected.stage ?? ''] ?? selected.stage ?? '未记录'} · {selected.progress}%</p><p>开始：{selected.started_at ? new Date(selected.started_at).toLocaleString('zh-CN') : '未记录'}</p><p>结束：{selected.finished_at ? new Date(selected.finished_at).toLocaleString('zh-CN') : '未记录'}</p>{selected.error_message && <Alert type="error" showIcon message="处理失败" description={selected.error_message} />}<Alert type="info" showIcon message="任务仅记录当前阶段和最终状态，历史阶段明细尚未采集。" /></> : <Empty />}</Drawer></div>
}
