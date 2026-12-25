import { useMemo, useState } from 'react'
import { ArrowRightOutlined, ClockCircleOutlined, CustomerServiceOutlined, EditOutlined, FileTextOutlined, HeartFilled, HeartOutlined, SearchOutlined, StarOutlined } from '@ant-design/icons'
import { Alert, Button, Empty, Input, Spin, Tag } from 'antd'
import { useQuery } from '@tanstack/react-query'
import { useAgents } from '../hooks/useApi'
import { getInsights } from '../services/api'
import type { AIApplicationType, PageKey } from '../types'

type Scene = '报告撰写' | '智能客服' | '制度与合同审校' | '营销内容' | '办公提效'
type WorkApp = { id: string; name: string; description: string; scene: Scene; ready: boolean }
const scenes: { name: Scene; description: string; icon: string }[] = [
  { name: '报告撰写', description: '行业研究、经营分析、项目周报', icon: '▤' },
  { name: '智能客服', description: '产品咨询、售后政策、订单问题', icon: '◉' },
  { name: '制度与合同审校', description: '合同风险、制度合规、条款比对', icon: '◇' },
  { name: '营销内容', description: '多渠道文案、活动方案、销售话术', icon: '✎' },
  { name: '办公提效', description: '会议纪要、邮件、制度问答', icon: '▧' },
]
const sceneByType: Record<AIApplicationType, Scene> = { knowledge_qa: '办公提效', customer_service: '智能客服', report_writer: '报告撰写', copywriter: '营销内容' }
const readList = (key: string): string[] => { try { const value = JSON.parse(localStorage.getItem(key) ?? '[]'); return Array.isArray(value) && value.every((item) => typeof item === 'string') ? value : [] } catch { return [] } }

export function OverviewPage({ onNavigate, onOpenAgent, onConfigureAgent, canManage, isAdmin }: { onNavigate: (page: PageKey) => void; onOpenAgent: (id: string) => void; onConfigureAgent: (id: string) => void; canManage: boolean; isAdmin: boolean }) {
  const { data: agents = [], isLoading, isError } = useAgents()
  const { data: insights, isError: insightsError } = useQuery({ queryKey: ['workbench-insights', 30], queryFn: () => getInsights(30), enabled: isAdmin, retry: false })
  const [scene, setScene] = useState<Scene | null>(null)
  const [search, setSearch] = useState('')
  const [favorites, setFavorites] = useState<string[]>(() => readList('workbench-favorites'))
  const [recent, setRecent] = useState<string[]>(() => readList('workbench-recent'))
  const apps = useMemo<WorkApp[]>(() => agents.filter((agent) => agent.enabled && (canManage || agent.publishedVersion)).map((agent) => ({ id: agent.id, name: agent.name, description: agent.description || '暂无用途说明', scene: sceneByType[agent.applicationType] ?? '办公提效', ready: Boolean(agent.publishedVersion) })), [agents, canManage])
  const visible = apps.filter((app) => (!scene || app.scene === scene) && `${app.name} ${app.description} ${app.scene}`.toLowerCase().includes(search.trim().toLowerCase()))
  const toggleFavorite = (id: string) => setFavorites((current) => { const next = current.includes(id) ? current.filter((item) => item !== id) : [...current, id]; localStorage.setItem('workbench-favorites', JSON.stringify(next)); return next })
  const openApp = (app: WorkApp) => { if (!app.ready) { onConfigureAgent(app.id); return }; setRecent((current) => { const next = [app.id, ...current.filter((id) => id !== app.id)].slice(0, 5); localStorage.setItem('workbench-recent', JSON.stringify(next)); return next }); onOpenAgent(app.id) }
  const hour = new Date().getHours()
  return <div className="page-container workbench-page"><div className="workbench-heading"><div><span className="workbench-eyebrow">WORKSPACE</span><h1>{hour < 12 ? '上午好' : hour < 18 ? '下午好' : '晚上好'}，欢迎来到工作台</h1><p>选择一个业务应用开始工作，或查找你需要的能力。</p></div></div>
    {isError && <Alert type="error" showIcon message="应用列表加载失败，请检查服务连接。" />}
    <Input size="large" className="workbench-search" prefix={<SearchOutlined />} placeholder="搜索应用，例如「报告」「合同」「客服」" value={search} onChange={(event) => setSearch(event.target.value)} allowClear />
    {canManage && <section className="renovation-demo" aria-label="家装知识中台演示">
      <div><span className="renovation-demo-label">业务场景 · 可操作演示</span><h2>家装知识治理与检索</h2><p>使用虚构的施工规范、报价表和合同，体验导入、分块预览、检索测试与 Case 回流。</p></div>
      <div className="renovation-demo-body"><div><strong>1. 下载示例资料</strong><div className="renovation-demo-files"><a href="/demo/家装施工规范-演示.pdf" download>施工规范 PDF</a><a href="/demo/装修报价表-演示.xlsx" download>报价表 Excel</a><a href="/demo/装修合同-演示.docx" download>合同 Word</a></div><small>示例内容与价格均为虚构，不用于实际施工、报价或合同。</small></div>
        <div><strong>2. 导入并设置分块</strong><p>在知识库中选择文件，尝试按标题、按长度或其他方式预览分块。</p><Button onClick={() => onNavigate('knowledge')}>进入知识库</Button></div>
        <div><strong>3. 测试并持续优化</strong><p>试问：卫生间防水施工有什么验收要求？对话日志可回流到评测集。</p>{isAdmin && <Button onClick={() => onNavigate('logs')}>查看日志与评测集</Button>}</div></div>
      <div className="renovation-demo-note">检索与问答需要配置可用模型；当前角色选择仅影响界面操作，知识库内容由所有角色共享。</div>
    </section>}
    <div className="workbench-layout"><main><div className="workbench-scenes">{scenes.map((item) => <button key={item.name} className={`workbench-scene ${scene === item.name ? 'active' : ''}`} onClick={() => setScene(scene === item.name ? null : item.name)} aria-pressed={scene === item.name}><span className="workbench-scene-icon">{item.icon}</span><strong>{item.name}</strong><small>{item.description}</small><em>{apps.filter((app) => app.scene === item.name).length} 个应用</em></button>)}</div>
      <div className="workbench-section-title"><div><h2>{scene ?? '全部应用'}</h2><span>{visible.length} 个应用</span></div>{scene && <Button type="link" onClick={() => setScene(null)}>查看全部</Button>}</div>
      {isLoading ? <Spin /> : visible.length ? <div className="workbench-app-grid">{visible.map((app) => <article className="workbench-app" key={app.id}><div className="workbench-app-head"><span className="workbench-app-icon">{app.scene === '智能客服' ? <CustomerServiceOutlined /> : app.scene === '营销内容' ? <EditOutlined /> : <FileTextOutlined />}</span><div><strong>{app.name}</strong><span>AI 应用 {!app.ready && <Tag>待配置或开发</Tag>}</span></div><button className="workbench-favorite" aria-label={`${favorites.includes(app.id) ? '取消收藏' : '收藏'} ${app.name}`} onClick={() => toggleFavorite(app.id)}>{favorites.includes(app.id) ? <HeartFilled /> : <HeartOutlined />}</button></div><p>{app.description}</p><div className="workbench-app-footer"><span>{app.scene}</span><button onClick={() => openApp(app)}>{app.ready ? '开始使用' : '查看配置'} <ArrowRightOutlined /></button></div></article>)}</div> : <Empty description="没有找到匹配的应用" />}</main>
      <aside className="workbench-side"><section className="workbench-side-card"><h3><StarOutlined /> 我的收藏</h3>{favorites.map((id) => apps.find((app) => app.id === id)).filter((app): app is WorkApp => Boolean(app)).map((app) => <button className="workbench-side-row" key={app.id} onClick={() => openApp(app)}><span>{app.name}</span><ArrowRightOutlined /></button>)}{!favorites.some((id) => apps.some((app) => app.id === id)) && <p className="workbench-empty">收藏应用后会显示在这里</p>}<small>收藏保存在当前浏览器</small></section>
      <section className="workbench-side-card"><h3><ClockCircleOutlined /> 最近使用</h3>{recent.map((id) => apps.find((app) => app.id === id)).filter((app): app is WorkApp => Boolean(app)).map((app) => <button className="workbench-side-row" key={app.id} onClick={() => openApp(app)}><span>{app.name}<small>{app.scene}</small></span><ArrowRightOutlined /></button>)}{!recent.some((id) => apps.some((app) => app.id === id)) && <p className="workbench-empty">使用应用后会显示在这里</p>}</section>
      {isAdmin && <section className="workbench-side-card workbench-activity"><h3>最近 30 天业务情况</h3>{insightsError ? <p className="workbench-empty">暂时无法读取统计数据</p> : <div className="workbench-metrics"><div><span>应用调用</span><strong>{insights?.calls.toLocaleString() ?? '—'}</strong></div><div><span>匿名会话</span><strong>{insights?.anonymous_sessions.toLocaleString() ?? '—'}</strong></div></div>}<small>按 UTC 日期统计，匿名会话不等于用户数</small></section>}
      <section className="workbench-side-card"><h3>业务应用</h3><p className="workbench-empty">查看并配置已有应用。</p><Button onClick={()=>onNavigate('agents')}>前往 AI 应用</Button></section></aside></div></div>
}
