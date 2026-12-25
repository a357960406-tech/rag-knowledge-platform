import { useEffect, useState } from 'react'
import { Alert, Button, Card, Empty, Input, Space, Spin, Tag, message } from 'antd'
import { api, workflowApi, type ApplicationVersion, type WorkflowRun } from '../services/api'

export function WorkflowChatPage({version, sessionId}:{version:ApplicationVersion;sessionId:string}) {
  const [query,setQuery]=useState('')
  const [runs,setRuns]=useState<WorkflowRun[]>([])
  const [loading,setLoading]=useState(true)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [toast,holder]=message.useMessage()
  const refresh=async()=>{try{setRuns(await workflowApi.sessions(version.agent_id,sessionId,version.version_number));setError('')}catch(e){setError(e instanceof Error?e.message:'运行记录读取失败')}finally{setLoading(false)}}
  useEffect(()=>{setRuns([]);setLoading(true);void refresh()},[version.agent_id,version.version_number,sessionId])
  const execute=async()=>{if(!query.trim())return;setBusy(true);try{const result=await workflowApi.run(version.agent_id,query.trim(),sessionId,version.version_number);setQuery('');await refresh();if(result.status==='failed')toast.error('流程执行失败，请查看节点异常')}catch(e){toast.error(e instanceof Error?e.message:'运行失败')}finally{setBusy(false)}}
  const download=async(runId:string,nodeId:string,filename:string)=>{try{const blob=await workflowApi.download(version.agent_id,runId,nodeId);const url=URL.createObjectURL(blob);const link=document.createElement('a');link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();window.setTimeout(()=>URL.revokeObjectURL(url),1000)}catch(e){toast.error(e instanceof Error?e.message:'下载失败')}}
  return <div className="page-container">{holder}<div className="observe-title"><div><h2>{version.config.name}</h2><p>线上版本 v{version.version_number} · 每次提交独立运行一次流程</p></div></div>{error&&<Alert type="error" showIcon message={error}/>}<Card><Input.TextArea rows={4} value={query} onChange={(e)=>setQuery(e.target.value)} placeholder="输入任务内容"/><Button type="primary" style={{marginTop:12}} disabled={!query.trim()} loading={busy} onClick={()=>void execute()}>运行应用</Button></Card>{loading?<Spin/>:!runs.length?<Empty description="暂无运行记录"/>:runs.map((run)=><Card key={run.id} style={{marginTop:16}} title={<Space><span>{run.query}</span><Tag color={run.status==='succeeded'?'green':'red'}>{run.status==='succeeded'?'完成':'失败'}</Tag></Space>}><p style={{whiteSpace:'pre-wrap'}}>{run.output || run.events.find((event)=>event.error)?.error || '无输出'}</p>{run.events.flatMap((event)=>(event.citations??[]).map((citation)=><Button key={`${event.node_id}-${citation.documentId}`} type="link" onClick={()=>window.open(api.documentContentUrl(citation.documentId),'_blank','noopener,noreferrer')}>来源：{citation.file}</Button>))}{run.events.filter((event)=>event.file_name).map((event)=><Button key={event.node_id} onClick={()=>void download(run.id,event.node_id,event.file_name!)}>下载 {event.file_name}</Button>)}</Card>)}</div>
}
