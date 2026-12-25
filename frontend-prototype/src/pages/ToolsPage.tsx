import { useState } from 'react'
import { Button, Card, Form, Input, Modal, Tag, message } from 'antd'
import { FileWordOutlined } from '@ant-design/icons'
import { env } from '../config/env'
import type { PageKey } from '../types'
import { PageHeader } from '../components/PageHeader'

export function ToolsPage({ onNavigate }: { onNavigate: (page: PageKey) => void }) {
  const [open,setOpen] = useState(false)
  const [busy,setBusy] = useState(false)
  const [form] = Form.useForm<{title:string;content:string}>()
  const [toast,holder] = message.useMessage()
  const exportWord = async () => {
    try {
      const values = await form.validateFields()
      setBusy(true)
      const response = await fetch(`${env.apiBaseUrl}/builtin-tools/word`, {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)})
      if (!response.ok) throw new Error(`导出失败（HTTP ${response.status}）`)
      const blob = await response.blob()
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url; link.download = `${values.title.replace(/[\\/:*?"<>|]/g,'_') || '报告'}.docx`
      document.body.append(link); link.click(); link.remove(); window.setTimeout(()=>URL.revokeObjectURL(url), 1000)
      setOpen(false); toast.success('Word 文档已生成')
    } catch(e) {if (e instanceof Error) toast.error(e.message)} finally {setBusy(false)}
  }
  return <div className="page-container">{holder}<PageHeader eyebrow="APPLICATION TOOLS" title="内置工具" description="手动使用应用辅助工具。Agent 调用外部工具的能力仍在开发中。" actions={<Button onClick={()=>onNavigate('agents')}>返回应用</Button>}/><div className="prototype-card-grid"><Card className="prototype-item-card"><div className="prototype-card-title"><span className="prototype-card-icon"><FileWordOutlined /></span><div><strong>导出 Word 文档</strong><div><Tag color="green">手动使用</Tag></div></div></div><p>将标题和文本生成 Word 文档，支持 Markdown 标题与项目符号。</p><Button type="primary" onClick={()=>setOpen(true)}>使用工具</Button></Card></div><Modal title="导出 Word 文档" open={open} onCancel={()=>setOpen(false)} onOk={()=>void exportWord()} confirmLoading={busy} okText="生成并下载" cancelText="取消"><p>支持 #、##、### 标题和以“- ”开头的项目符号；其他内容按普通段落导出。</p><Form form={form} layout="vertical"><Form.Item name="title" label="文档标题" rules={[{required:true,message:'请输入标题'}]}><Input maxLength={200}/></Form.Item><Form.Item name="content" label="正文" rules={[{required:true,message:'请输入正文'}]}><Input.TextArea rows={10} maxLength={200000}/></Form.Item></Form></Modal></div>
}
