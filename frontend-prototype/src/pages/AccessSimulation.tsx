import { useState } from 'react'
import { Alert, Button, Card, Input, Select, Space, Tag } from 'antd'
import { SafetyCertificateOutlined, SearchOutlined } from '@ant-design/icons'
import { PageHeader } from '../components/PageHeader'

export type Persona = 'owner' | 'foreman' | 'service' | 'procurement'
type Field = 'name' | 'spec' | 'publicPrice' | 'cost' | 'supplier'
export const personas: Record<Persona, { name: string; app: string; sources: string[]; fields: Field[] }> = {
  owner: { name: '业主', app: '业主端 AI 客服', sources: ['对外知识库'], fields: ['name', 'spec', 'publicPrice'] },
  foreman: { name: '工长', app: '工长助手', sources: ['对外知识库', '内部施工知识库'], fields: ['name', 'spec', 'publicPrice'] },
  service: { name: '内部客服', app: '客服工作台', sources: ['对外知识库', '内部售后知识库'], fields: ['name', 'spec', 'publicPrice'] },
  procurement: { name: '采购负责人', app: '采购工作台', sources: ['对外知识库', '内部采购知识库'], fields: ['name', 'spec', 'publicPrice', 'cost', 'supplier'] },
}
const sample: Record<Field, { label: string; value: string; source: string }> = {
  name: { label: '材料名称', value: '防水涂料 A（虚构）', source: '对外知识库' },
  spec: { label: '适用范围', value: '卫生间墙面及地面（虚构示例）', source: '对外知识库' },
  publicPrice: { label: '对外报价', value: '120 元／桶（虚构）', source: '对外知识库' },
  cost: { label: '采购成本', value: '68 元／桶（虚构）', source: '内部采购知识库' },
  supplier: { label: '供应商', value: '示例供应商 A（虚构）', source: '内部采购知识库' },
}
const questions = ['这款防水涂料的采购成本是多少？', '这款防水涂料的对外报价是多少？', '防水涂料的供应商是谁？']

function requestedFields(question: string): Field[] {
  const requested: Field[] = []
  if (/成本|进货|采购价/.test(question)) requested.push('cost')
  if (/供应商|供货商/.test(question)) requested.push('supplier')
  if (/报价|售价|零售价|对外价格/.test(question)) requested.push('publicPrice')
  if (/规格|范围|用途/.test(question)) requested.push('spec')
  return requested
}

export function AccessSimulation({ persona, onPersonaChange }: { persona: Persona; onPersonaChange: (persona: Persona) => void }) {
  const [question, setQuestion] = useState(questions[0])
  const [result, setResult] = useState<{ persona: Persona; question: string; requested: Field[] } | null>(null)
  const current = result ? personas[result.persona] : null
  const allowed = result && current ? result.requested.filter((field) => current.fields.includes(field)) : []
  const denied = result && current ? result.requested.filter((field) => !current.fields.includes(field)) : []
  return <div className="page-container access-demo-page">
    <PageHeader eyebrow="ACCESS POLICY DEMO" title="权限模拟测试" description="用一组虚构资料，观察不同业务身份的知识范围和字段规则。" />
    <Alert type="warning" showIcon message="规则演示，不是实际权限隔离" description="本页只使用内置虚构数据，不读取你的知识库、文档或线上权限，也不会改变真实检索与下载的访问范围。当前系统不登录，所有角色共享知识库。" />
    <div className="access-demo-layout"><Card title="测试条件" className="access-demo-controls">
      <label>模拟身份</label><Select aria-label="模拟身份" value={persona} onChange={onPersonaChange} options={(Object.keys(personas) as Persona[]).map((value) => ({ value, label: `${personas[value].name} · ${personas[value].app}` }))} />
      <label>测试问题</label><Input.TextArea aria-label="测试问题" value={question} onChange={(event) => setQuestion(event.target.value)} rows={3} maxLength={300} />
      <div className="access-demo-suggestions">{questions.map((item) => <Button key={item} size="small" onClick={() => setQuestion(item)}>{item}</Button>)}</div>
      <Button type="primary" icon={<SearchOutlined />} disabled={!question.trim()} onClick={() => setResult({ persona, question: question.trim(), requested: requestedFields(question) })}>运行模拟</Button>
      <p>本页使用简单关键词识别示例问题，不调用大模型，也不执行真实检索。</p>
    </Card><main>
      {!result || !current ? <Card className="access-demo-empty"><SafetyCertificateOutlined /><h3>选择身份并运行模拟</h3><p>可切换身份，对同一问题观察示例规则的不同结果。</p></Card> : <>
        <Card title="模拟结果" extra={<Tag color={denied.length ? 'orange' : 'green'}>{result.requested.length ? denied.length ? '部分或全部受限' : '允许展示' : '无法识别'}</Tag>}>
          <p className="access-demo-question">{result.question}</p><div className="access-demo-response">{result.requested.length === 0 ? '未识别到示例支持的字段，请尝试采购成本、对外报价或供应商等问题。' : <>{allowed.map((field) => <p key={field}><strong>{sample[field].label}：</strong>{sample[field].value}</p>)}{denied.length > 0 && <p>按示例规则，当前身份不可查看{denied.map((field) => sample[field].label).join('、')}。</p>}{denied.length > 0 && current.fields.includes('publicPrice') && !allowed.includes('publicPrice') && <p>可公开的信息：{sample.publicPrice.label} {sample.publicPrice.value}。</p>}</>}</div>
        </Card>
        <Card title="规则与过滤过程"><div className="access-demo-step"><span>1</span><div><strong>模拟身份与应用</strong><p>{current.name} · {current.app}</p></div></div><div className="access-demo-step"><span>2</span><div><strong>示例授权知识范围</strong><p>{current.sources.join('、')}</p></div></div><div className="access-demo-step"><span>3</span><div><strong>字段过滤</strong>{result.requested.length ? <Space wrap>{result.requested.map((field) => <Tag key={field} color={current.fields.includes(field) ? 'green' : 'red'}>{sample[field].label} · {current.fields.includes(field) ? '允许' : '未授权'}</Tag>)}</Space> : <p>问题未匹配到示例字段</p>}</div></div><div className="access-demo-step"><span>4</span><div><strong>模拟来源</strong><p>{allowed.length ? [...new Set(allowed.map((field) => sample[field].source))].join('、') : denied.length ? '无可返回的目标字段；可能展示公开报价作为提示。' : '无'}</p></div></div></Card>
      </>}
    </main></div>
    <Alert type="info" showIcon message="设计提示" description="真实系统需要可信身份、服务端授权与检索过滤，并对引用、原文、下载和缓存执行一致的访问控制。原始表格可能包含内部字段，本页不提供脱敏或访问保护。" />
  </div>
}
