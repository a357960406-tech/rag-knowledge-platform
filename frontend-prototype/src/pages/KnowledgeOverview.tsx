import { Alert, Button, Card, Empty, Spin, Tag } from 'antd'
import { useQuery } from '@tanstack/react-query'
import { BarChartOutlined, DatabaseOutlined, FileSearchOutlined, FolderOpenOutlined, SafetyCertificateOutlined } from '@ant-design/icons'
import { useAgents, useKnowledgeBases } from '../hooks/useApi'
import { getInsights } from '../services/api'
import type { PageKey, Role } from '../types'

export function KnowledgeOverview({ role, onNavigate, onOpenKnowledge, onCases, onLogs, onHome }: { role: Role; onNavigate: (page: PageKey) => void; onOpenKnowledge: (id: string) => void; onCases: () => void; onLogs: () => void; onHome: () => void }) {
  const { data: bases = [], isLoading, isError } = useKnowledgeBases()
  const { data: agents = [] } = useAgents()
  const { data: insights, isError: insightsError } = useQuery({ queryKey: ['workbench-insights', 30], queryFn: () => getInsights(30), enabled: role === 'admin', retry: false })
  const totalFiles = bases.reduce((total, base) => total + base.documentCount, 0)
  const totalChunks = bases.reduce((total, base) => total + base.chunkCount, 0)
  const published = agents.filter((agent) => agent.enabled && Boolean(agent.publishedVersion) && ['knowledge_qa', 'report_writer'].includes(agent.applicationType)).length
  const stats = [
    { label: '知识库', value: bases.length, unit: '个', detail: '已创建的知识库' },
    { label: '文档', value: totalFiles, unit: '份', detail: '知识库中的文件' },
    { label: '知识分块', value: totalChunks, unit: '块', detail: '已记录的知识片段' },
    { label: '已发布应用', value: published, unit: '个', detail: '可用于工作台的应用' },
  ]
  return <div className="page-container knowledge-overview">
    <header className="knowledge-overview-header"><button type="button" className="knowledge-home-link" onClick={onHome} aria-label="刷新并返回首页"><span className="knowledge-home-eyebrow">RAG KNOWLEDGE PLATFORM</span><strong role="heading" aria-level={1}>RAG 知识中台</strong><span className="knowledge-home-description">集中管理企业知识，持续验证检索效果，为业务应用提供知识支持。</span></button><Button type="primary" icon={<FolderOpenOutlined />} onClick={() => onNavigate('knowledge')}>管理知识库</Button></header>
    {isError && <Alert type="error" showIcon message="知识概览加载失败，请检查后端连接。" />}
    <div className="knowledge-overview-stats">{stats.map((stat) => <Card key={stat.label}><span>{stat.label}</span><strong>{isLoading ? '—' : stat.value.toLocaleString()} <small>{stat.unit}</small></strong><p>{stat.detail}</p></Card>)}</div>
    <div className="knowledge-overview-layout"><main>
      <div className="knowledge-overview-section"><div><h2>知识库概览</h2><p>查看文档、分块和构建状态</p></div><Button type="link" onClick={() => onNavigate('knowledge')}>查看全部</Button></div>
      {isLoading ? <Spin /> : bases.length ? <div className="knowledge-overview-bases">{bases.slice(0, 6).map((base) => <button key={base.id} onClick={() => onOpenKnowledge(base.id)}><span className="knowledge-overview-base-icon"><DatabaseOutlined /></span><span><strong>{base.name}</strong><small>{base.documentCount} 份文档 · {base.chunkCount.toLocaleString()} 个分块</small></span><Tag color={base.failedDocumentCount ? 'error' : base.status === 'healthy' ? 'green' : 'processing'}>{base.failedDocumentCount ? `${base.failedDocumentCount} 个文件失败` : base.status === 'healthy' ? '可用' : '更新中'}</Tag></button>)}</div> : <Empty description="暂无知识库，请先创建" />}
      <div className="knowledge-overview-section"><div><h2>常用操作</h2><p>从知识入库到效果评测</p></div></div>
      <div className="knowledge-overview-actions"><button onClick={() => onNavigate('knowledge')}><FolderOpenOutlined /><strong>导入与分块</strong><span>选择文件，预览并调整分块</span></button><button onClick={() => onNavigate('knowledge')}><FileSearchOutlined /><strong>召回测试</strong><span>进入知识库测试知识检索</span></button>{role === 'admin' && <button onClick={onCases}><SafetyCertificateOutlined /><strong>评测集与 Bad Case</strong><span>从日志回流案例并执行评测</span></button>}<button onClick={() => onNavigate('agents')}><BarChartOutlined /><strong>应用管理</strong><span>绑定知识库，配置与调试应用</span></button></div>
      <Alert style={{ marginTop: 20 }} type="info" showIcon message="业主端与内部助手" description="在应用中分别创建业主端和内部助手，并为每个应用选择知识库。对外知识可供两个应用使用；内部资料应单独管理。当前人员权限仅供模拟，尚未实现真实访问隔离，请勿上传敏感资料。" />
      {role !== 'user' && <section className="renovation-demo" aria-label="家装行业演示资料"><div><span className="renovation-demo-label">行业演示 · 虚构资料</span><h2>家装行业知识治理</h2><p>下载样例后，在知识库中导入并体验不同文档的分块与检索。</p></div><div className="renovation-demo-files"><a href="/demo/家装施工规范-演示.pdf" download>施工规范 PDF</a><a href="/demo/装修报价表-演示.xlsx" download>装修报价 Excel</a><a href="/demo/装修施工合同范本-演示.docx" download>施工合同</a><a href="/demo/装修增项变更协议-演示.docx" download>增项变更协议</a><a href="/demo/装修售后保修约定-演示.docx" download>售后保修约定</a></div><small>示例内容与价格均为虚构，不作为实际施工、报价或合同依据。</small></section>}
    </main><aside>
      {role === 'admin' && <Card title="近 30 天调用"><div className="knowledge-overview-call-stats"><div><span>应用调用</span><strong>{insightsError ? '不可用' : insights?.calls.toLocaleString() ?? '—'}</strong></div><div><span>匿名会话</span><strong>{insightsError ? '不可用' : insights?.anonymous_sessions.toLocaleString() ?? '—'}</strong></div></div><p>按 UTC 日期统计；匿名会话数不等于用户数。</p><Button type="link" onClick={onLogs}>查看调用日志</Button></Card>}
      <Card title="使用说明"><p>导入支持 Word、PDF、Markdown、表格和图片。扫描件及图片识别需要配置云端 OCR。</p><p>向量检索、重排和对话需配置相应模型。</p><p>当前无需登录，角色选择只影响界面操作；所有角色共享知识库。</p></Card>
    </aside></div>
  </div>
}
