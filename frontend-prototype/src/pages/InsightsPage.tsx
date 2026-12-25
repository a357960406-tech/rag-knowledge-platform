import { useEffect, useState } from 'react'
import { Alert, Button, Card, Empty, Segmented, Table, Tag } from 'antd'
import { PageHeader } from '../components/PageHeader'
import { getInsights, type InsightsData } from '../services/api'
import type { PageKey } from '../types'

export function InsightsPage({ onNavigate }: { onNavigate: (page: PageKey) => void }) {
  const [days, setDays] = useState(7)
  const [data, setData] = useState<InsightsData | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  useEffect(() => {
    let active = true
    setLoading(true); setError(''); setData(null)
    getInsights(days).then((result) => { if (active) setData(result) }).catch((e: unknown) => { if (active) setError(e instanceof Error ? e.message : '看板加载失败') }).finally(() => { if (active) setLoading(false) })
    return () => { active = false }
  }, [days])
  const max = Math.max(1, ...(data?.daily.map((day) => day.count) ?? []))
  const stats = [
    ['调用次数', data?.calls.toLocaleString() ?? '—'],
    ['匿名会话数', data?.anonymous_sessions.toLocaleString() ?? '—'],
    ['Token 消耗', data?.tokens.toLocaleString() ?? '—'],
    ['请求成功率', data && data.calls ? `${(data.successes / data.calls * 100).toFixed(1)}%` : '—'],
    ['满意度', '未采集'],
  ]
  return <div className="page-container insights-page"><PageHeader eyebrow="INSIGHTS" title="运营看板" description="查看应用使用情况和检索无结果的问题。" actions={<Segmented value={days} onChange={(value) => setDays(Number(value))} options={[{label:'最近 7 天',value:7},{label:'最近 30 天',value:30}]} />} />
    <div className="prototype-note">根据已记录的问答请求统计，排除评测运行，按 UTC 日期分组。匿名会话数不等于用户数；满意度和转人工数据尚未采集。</div>
    {error && <Alert type="error" showIcon message="无法读取运营数据" description={error} />}
    <div className="insights-stats">{stats.map(([name,value]) => <Card key={name} loading={loading}><span>{name}</span><strong>{value}</strong><small>{name === '满意度' ? '暂无反馈数据' : '当前时间范围'}</small></Card>)}</div>
    <div className="insights-grid"><Card title="每日调用" loading={loading}><div className="insights-chart">{data?.daily.map((day,index) => <div key={day.date} title={`${day.date}: ${day.count} 次`}><span style={{height:`${day.count / max * 100}%`}}/><small>{days === 7 || index % 5 === 0 || index === days - 1 ? day.date.slice(5) : ''}</small></div>)}</div></Card><Card title="应用调用排行" loading={loading}><div className="prototype-list">{data?.ranking.length ? data.ranking.map((row,index) => <div className="ranking-row" key={row.id}><b>{index + 1}</b><span>{row.name}</span><strong>{row.count}</strong><Tag>次调用</Tag></div>) : <Empty description="暂无调用记录"/>}</div></Card></div>
    <Card className="insights-gap" title={<div>知识缺口 <span>仅统计已记录检索数量且检索结果为零的相同问题</span></div>} loading={loading}><Table pagination={{pageSize:8,hideOnSinglePage:true}} rowKey="query" dataSource={data?.gaps ?? []} columns={[{title:'问题',dataIndex:'query'}, {title:'次数',dataIndex:'count'}, {title:'',render:()=> <Button type="link" onClick={()=>onNavigate('knowledge')}>前往知识库</Button>}]} /></Card>
    <Card className="insights-gap" title="差评与转人工"><Empty description="尚未接入用户反馈与转人工记录" /></Card>
  </div>
}
