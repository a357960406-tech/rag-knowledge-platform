import { useState } from 'react'
import { Button, Input, Modal, Popconfirm, Space, Table, Tag, message } from 'antd'
import { useQueryClient } from '@tanstack/react-query'
import { applicationVersionsApi, type ApplicationVersion } from '../services/api'
import type { ConversationAgent } from '../types'

export function ApplicationVersions({ agent }: { agent: ConversationAgent }) {
  const [open,setOpen] = useState(false)
  const [busy,setBusy] = useState(false)
  const [note,setNote] = useState('')
  const [versions,setVersions] = useState<ApplicationVersion[]>([])
  const [toast,holder] = message.useMessage()
  const client = useQueryClient()
  const load = async () => { try { setVersions(await applicationVersionsApi.list(agent.id)) } catch(e) {toast.error(e instanceof Error ? e.message : '版本读取失败')} }
  const publish = async () => { setBusy(true); try { await applicationVersionsApi.publish(agent.id,note.trim()); setNote(''); await Promise.all([load(),client.invalidateQueries({queryKey:['conversation-agents']})]); toast.success('已发布新版本') } catch(e) {toast.error(e instanceof Error ? e.message : '发布失败')} finally {setBusy(false)} }
  const activate = async (version:number) => { setBusy(true); try {await applicationVersionsApi.activate(agent.id,version); await Promise.all([load(),client.invalidateQueries({queryKey:['conversation-agents']})]); toast.success(`已切换到 v${version}`)} catch(e) {toast.error(e instanceof Error ? e.message : '切换失败')} finally {setBusy(false)} }
  return <>{holder}<Button onClick={()=>{setOpen(true);void load()}}>发布与版本</Button><Modal title={`${agent.name} · 发布与版本`} open={open} onCancel={()=>setOpen(false)} footer={<Button onClick={()=>setOpen(false)}>关闭</Button>} width={760}><p>发布会保存当前应用配置。工作台使用线上版本，调试继续使用草稿；知识库内容和模型服务仍使用当前配置。</p><Space.Compact block><Input placeholder="版本说明（可选）" value={note} onChange={(e)=>setNote(e.target.value)}/><Button type="primary" loading={busy} onClick={()=>void publish()}>发布新版本</Button></Space.Compact><Table rowKey="id" dataSource={versions} style={{marginTop:20}} pagination={{pageSize:5,hideOnSinglePage:true}} columns={[{title:'版本',render:(_,row)=><Space><strong>v{row.version_number}</strong>{agent.publishedVersion===row.version_number && <Tag color="green">线上</Tag>}</Space>},{title:'说明',dataIndex:'note',render:(value:string)=>value || '—'},{title:'发布时间',render:(_,row)=>new Date(row.created_at).toLocaleString('zh-CN')},{title:'配置',render:(_,row)=><span>知识库 {row.config.knowledge_base_ids.length} · 召回 {row.config.recall_count}</span>},{title:'操作',render:(_,row)=>row.version_number===agent.publishedVersion ? '当前版本' : <Popconfirm title={`切换到 v${row.version_number}？`} description="工作台新对话将使用该版本配置。" onConfirm={()=>void activate(row.version_number)}><Button disabled={busy}>切换</Button></Popconfirm>}]} /></Modal></>
}
