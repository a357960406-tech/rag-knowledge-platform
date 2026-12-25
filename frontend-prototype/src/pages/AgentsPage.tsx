import { useEffect, useState } from 'react'
import {
  CustomerServiceOutlined,
  EditOutlined,
  FileDoneOutlined,
  FileTextOutlined,
  PlusOutlined,
  RobotOutlined,
  SettingOutlined,
  SearchOutlined,
} from '@ant-design/icons'
import {
  Button,
  Card,
  Empty,
  Form,
  Input,
  InputNumber,
  message,
  Modal,
  Radio,
  Select,
  Segmented,
  Space,
  Switch,
  Tag,
  Tabs,
} from 'antd'
import type { ReactNode } from 'react'
import { PageHeader } from '../components/PageHeader'
import { ApplicationVersions } from './ApplicationVersions'
import { WorkflowEditor } from './WorkflowEditor'
import { useAgents, useCreateAgent, useKnowledgeBases, useModels, useUpdateAgent } from '../hooks/useApi'
import type { AIApplicationType, Role } from '../types'

const { TextArea } = Input

type ApplicationDefinition = {
  title: string
  shortTitle: string
  description: string
  color: string
  icon: ReactNode
  workflow: string[]
  defaultPrompt: string
  action: string
}

const applicationDefinitions: Record<AIApplicationType, ApplicationDefinition> = {
  knowledge_qa: {
    title: '企业知识问答', shortTitle: '知识问答', color: '#087fd5', icon: <RobotOutlined />,
    description: '基于企业知识库回答问题，展示可核验的文件引用。',
    workflow: ['理解问题', '知识召回', '重排筛选', '引用回答'],
    defaultPrompt: '只根据知识库回答，无法确认时明确说明，并保留原文件引用。', action: '对话调试',
  },
  customer_service: {
    title: 'AI 客服', shortTitle: 'AI 客服', color: '#0f9f7a', icon: <CustomerServiceOutlined />,
    description: '识别客户意图，依据产品与服务知识回答，并处理兜底和人工转接。',
    workflow: ['识别意图', '检索答案', '安全检查', '回复或转人工'],
    defaultPrompt: '你是企业客服助手。优先依据知识库解决问题，信息不足时澄清，符合转人工条件时停止生成并提示转接。', action: '客服调试',
  },
  report_writer: {
    title: '报告撰写', shortTitle: '报告写作', color: '#2563eb', icon: <FileDoneOutlined />,
    description: '从多份资料中规划大纲、分章节生成报告，并保留事实来源。',
    workflow: ['分析任务', '生成大纲', '分章检索写作', '校验与导出'],
    defaultPrompt: '根据选定资料撰写结构完整的报告。先规划大纲，再逐章生成；事实结论必须附来源，不得补写无依据数据。', action: '试写报告',
  },
  copywriter: {
    title: '前端文案生成', shortTitle: '文案生成', color: '#d97706', icon: <EditOutlined />,
    description: '结合产品信息与品牌规范，为页面组件生成多版本文案。',
    workflow: ['读取页面场景', '加载品牌语气', '生成多版本', '人工选择'],
    defaultPrompt: '依据产品事实和品牌语气生成前端文案，表达简洁自然，不使用无法证实的承诺。', action: '生成文案',
  },
}

type AppKind = '简易应用' | 'Chat Flow' | 'Agent'
type DemoApplication = { name: string; kind: AppKind; scene: string; status: string; description: string; model: AIApplicationType; workflow: string[] }
const demoApplications: DemoApplication[] = [
  { name: '业主端问答助手', kind: '简易应用', scene: '智能客服', status: '模板', description: '面向业主回答装修流程、合同约定与售后问题；创建时选择适合对外使用的知识库。', model: 'knowledge_qa', workflow: ['输入问题', '检索对外资料', '引用回答'] },
  { name: '内部业务助手', kind: '简易应用', scene: '办公提效', status: '模板', description: '面向内部人员查询施工规范、售后处理等业务知识；创建时选择所需知识库。', model: 'knowledge_qa', workflow: ['输入问题', '检索业务资料', '引用回答'] },
  { name: '装修知识问答', kind: '简易应用', scene: '办公提效', status: '模板', description: '基于施工规范与验收资料回答装修问题，并提供文件引用。', model: 'knowledge_qa', workflow: ['输入问题', '知识召回', '引用回答'] },
  { name: '装修合同问答', kind: '简易应用', scene: '制度与合同审校', status: '模板', description: '检索装修合同和变更协议，辅助查找相关条款。', model: 'knowledge_qa', workflow: ['输入问题', '检索条款', '引用回答'] },
  { name: '装修售后问答', kind: '简易应用', scene: '智能客服', status: '模板', description: '基于售后与保修资料回答常见问题。', model: 'knowledge_qa', workflow: ['输入问题', '检索保修资料', '引用回答'] },
]
const actualScene: Record<AIApplicationType, string> = { knowledge_qa: '办公提效', customer_service: '智能客服', report_writer: '报告撰写', copywriter: '营销内容' }
// 当前数据模型保存的是场景；分类按现有场景对应，未实现的执行能力仍由各应用状态标明。
const actualKind: Record<AIApplicationType, string> = { knowledge_qa: '简易应用', customer_service: 'Agent', report_writer: 'Chat Flow', copywriter: '简易应用' }
const scenes = ['报告撰写', '智能客服', '制度与合同审校', '营销内容', '办公提效']

export function AgentsPage({ role, onDebug, onOpenTools, openAgentId, onAgentOpened }: { role: Role; onDebug: (agentId: string) => void; onOpenTools: () => void; openAgentId?: string; onAgentOpened?: () => void }) {
  const [open, setOpen] = useState(false)
  const [createChoiceOpen, setCreateChoiceOpen] = useState(false)
  const [idea, setIdea] = useState('')
  const [workflowAgentId, setWorkflowAgentId] = useState<string>()
  const [editingId, setEditingId] = useState<string>()
  const [kind, setKind] = useState<string>('全部')
  const [scene, setScene] = useState('全部场景')
  const [search, setSearch] = useState('')
  const [form] = Form.useForm()
  const applicationType = Form.useWatch<AIApplicationType>('applicationType', form) ?? 'knowledge_qa'
  const [toast, holder] = message.useMessage()
  const { data: agents = [], isLoading } = useAgents()
  const { data: knowledgeBases = [] } = useKnowledgeBases()
  const { data: models = [] } = useModels(role === 'admin')
  const createAgent = useCreateAgent()
  const updateAgent = useUpdateAgent()
  const canManage = role !== 'user'
  const displayedAgents = agents.filter((item) => (kind === '全部' || actualKind[item.applicationType] === kind) && (scene === '全部场景' || actualScene[item.applicationType] === scene) && `${item.name} ${item.description}`.toLowerCase().includes(search.trim().toLowerCase()))
  const displayedExamples = demoApplications.filter((item) => (kind === '全部' || item.kind === kind) && (scene === '全部场景' || item.scene === scene) && `${item.name} ${item.description}`.toLowerCase().includes(search.trim().toLowerCase()))
  const llmModels = models.filter((item) => item.type === 'LLM').map((item) => ({ value: item.key, label: `${item.provider} · ${item.modelId}` }))
  const rerankModels = models.filter((item) => item.type === 'Rerank').map((item) => ({ value: item.key, label: `${item.provider} · ${item.modelId}` }))

  useEffect(() => {
    if (!openAgentId || !canManage) return
    const agent = agents.find((item) => item.id === openAgentId)
    if (!agent) return
    setEditingId(agent.id)
    form.resetFields()
    form.setFieldsValue({ ...agent, applicationType: agent.applicationType, ...agent.applicationSettings })
    setOpen(true)
    onAgentOpened?.()
  }, [openAgentId, canManage, agents, form, onAgentOpened])

  const openCreate = (type: AIApplicationType = 'knowledge_qa') => {
    const item = applicationDefinitions[type]
    setEditingId(undefined)
    form.resetFields()
    form.setFieldsValue({
      applicationType: type,
      systemPrompt: item.defaultPrompt,
      recallCount: 20,
      resultCount: 6,
      useRerank: true,
      unknownPolicy: 'clarify',
      handoffEnabled: true,
      reportTemplate: 'business',
      outputFormat: 'docx',
      citationRequired: true,
      brandTone: '专业、克制、清晰',
      channel: 'web',
      variants: 3,
    })
    setOpen(true)
  }

  const create = async () => {
    try {
      const values = await form.validateFields()
      const input = {
        name: values.name,
        description: values.description,
        systemPrompt: values.systemPrompt,
        knowledgeBaseIds: values.knowledgeBaseIds,
        llmModelConfigId: values.llmModelConfigId,
        rerankModelConfigId: values.rerankModelConfigId,
        recallCount: values.recallCount,
        resultCount: values.resultCount,
        useRerank: values.useRerank,
        applicationType: values.applicationType as AIApplicationType,
        applicationSettings: {
          welcomeMessage: values.welcomeMessage,
          unknownPolicy: values.unknownPolicy,
          handoffEnabled: values.handoffEnabled,
          reportTemplate: values.reportTemplate,
          outputFormat: values.outputFormat,
          citationRequired: values.citationRequired,
          brandTone: values.brandTone,
          channel: values.channel,
          variants: values.variants,
        },
      }
      const wasEditing = Boolean(editingId)
      const agent = editingId
        ? await updateAgent.mutateAsync({ agentId: editingId, input })
        : await createAgent.mutateAsync(input)
      setOpen(false)
      setEditingId(undefined)
      form.resetFields()
      toast.success(wasEditing ? 'AI 应用配置已保存' : `${applicationDefinitions[input.applicationType].title}已创建`)
      if (!wasEditing && input.applicationType === 'knowledge_qa') onDebug(agent.id)
    } catch (error) {
      if (error instanceof Error) toast.error(error.message)
    }
  }

  const editAgent = (agent: (typeof agents)[number]) => {
    setEditingId(agent.id)
    form.resetFields()
    form.setFieldsValue({ ...agent, applicationType: agent.applicationType, ...agent.applicationSettings })
    setOpen(true)
  }

  const workflowAgent = agents.find((agent) => agent.id === workflowAgentId)
  if (workflowAgent) return <WorkflowEditor agent={workflowAgent} onBack={() => setWorkflowAgentId(undefined)} />
  const definition = applicationDefinitions[applicationType]

  return (
    <div className="page-container agents-page">
      {holder}
      <PageHeader
        eyebrow="AI APPLICATION STUDIO"
        title="应用"
        description="搭建、调试和发布 AI 应用。发布后出现在业务人员的工作台。"
        actions={canManage ? <Space><Button onClick={onOpenTools}>内置工具</Button><Button type="primary" icon={<PlusOutlined />} onClick={() => setCreateChoiceOpen(true)}>新建应用</Button></Space> : undefined}
      />

      <div className="apps-filter-bar">
        <Segmented aria-label="应用类型筛选" value={kind} onChange={(value) => setKind(String(value))} options={['全部', '简易应用', 'Chat Flow', 'Agent']} />
        <Select aria-label="应用场景筛选" value={scene} onChange={setScene} options={['全部场景', ...scenes].map((value) => ({ value, label: value }))} />
        <Input prefix={<SearchOutlined />} placeholder="搜索应用" value={search} onChange={(event) => setSearch(event.target.value)} allowClear />
      </div>
      <p className="apps-filter-note">分类按应用场景对应；模板需创建后才能使用。部分场景能力仍在开发。</p>

      {!isLoading && !displayedAgents.length && !displayedExamples.length ? (
        <Card bordered={false}><Empty description="没有找到匹配的应用" /></Card>
      ) : (
        <div className="agent-card-grid app-catalog-grid">
          {displayedAgents.map((agent) => {
            const item = applicationDefinitions[agent.applicationType]
            return (
              <Card key={agent.id} bordered={false} className="agent-card actual-app-card">
                <div className="agent-card-head">
                  <span className="agent-icon" style={{ color: item.color, background: `${item.color}12` }}>{item.icon}</span>
                  <div><h3>{agent.name}</h3><Tag color="blue">{actualKind[agent.applicationType]}</Tag><Tag color={agent.publishedVersion ? 'green' : 'default'}>{agent.publishedVersion ? `已发布 · v${agent.publishedVersion}` : '草稿'}</Tag></div>
                </div>
                <p>{agent.description || item.description}</p>
                <div className="actual-app-summary"><span>{agent.knowledgeBaseIds.length ? `已关联 ${agent.knowledgeBaseIds.length} 个知识库` : '未关联知识库'}</span><span>更新于 {agent.updatedAt}</span></div>
                <div className="agent-card-actions">
                  <Space>
                    <Button icon={<SettingOutlined />} disabled={!canManage} onClick={() => agent.applicationType === 'report_writer' ? setWorkflowAgentId(agent.id) : editAgent(agent)}>编排</Button>{canManage && agent.applicationType === 'report_writer' && <Button onClick={() => editAgent(agent)}>配置</Button>}{canManage && (['knowledge_qa','report_writer'].includes(agent.applicationType) || agent.publishedVersion) && <ApplicationVersions agent={agent} />}
                    <Button
                      type="primary"
                      icon={item.icon}
                      title={agent.applicationType === 'knowledge_qa' ? undefined : '请在编排页面运行已配置的基础工作流'}
                      disabled={agent.applicationType !== 'knowledge_qa' || !agent.enabled || !agent.knowledgeBaseIds.length}
                      onClick={() => onDebug(agent.id)}
                    >
                      试用
                    </Button>
                  </Space>
                </div>
              </Card>
            )
          })}
          {displayedExamples.map((app) => <Card key={app.name} bordered={false} className="agent-card demo-app-card"><div className="demo-app-head"><span className="agent-icon">{applicationDefinitions[app.model].icon}</span><div><h3>{app.name}</h3><Tag color="blue">{app.kind}</Tag><Tag>模板</Tag></div></div><p>{app.description}</p><div className="demo-app-scene">{app.scene} <span>· 需创建并配置</span></div><div className="agent-card-actions"><Button disabled={!canManage} onClick={() => { openCreate(app.model); form.setFieldValue('name', `${app.name} 副本`) }}>使用模板</Button><span>{app.model === 'knowledge_qa' ? '可创建知识问答应用' : app.model === 'report_writer' ? '可创建基础工作流' : '场景流程待开发'}</span></div></Card>)}
          {canManage && <button className="agent-create-card" onClick={() => setCreateChoiceOpen(true)}><PlusOutlined /><strong>新建 AI 应用</strong><span>选择场景并配置应用工作流</span></button>}
        </div>
      )}

      <Modal title="新建应用" open={createChoiceOpen} onCancel={() => setCreateChoiceOpen(false)} footer={null} width={760}>
        <Tabs items={[
          { key: 'templates', label: '从业务模板', children: <div className="application-template-grid">{(Object.entries(applicationDefinitions) as Array<[AIApplicationType, ApplicationDefinition]>).map(([key, item]) => <button key={key} className="application-template-card" onClick={() => { setCreateChoiceOpen(false); openCreate(key) }}><span className="application-type-icon" style={{ color: item.color, background: `${item.color}12` }}>{item.icon}</span><div><strong>{item.title}</strong><p>{item.description}</p></div><small>{item.workflow.join(' → ')}</small></button>)}</div> },
          { key: 'blank', label: '空白应用', children: <div className="prototype-choice"><p>从空白配置开始创建应用。</p><Button type="primary" onClick={() => { setCreateChoiceOpen(false); openCreate() }}>开始配置</Button></div> },
          { key: 'ai', label: 'AI 帮我搭建', children: <div className="prototype-choice"><p>描述谁使用、需要完成的任务及所需知识。</p><TextArea rows={5} value={idea} onChange={(event) => setIdea(event.target.value)} placeholder="例如：客服部门需要一个售后助手，回答保修和退换货政策。" /><p className="prototype-help">原型展示：暂不自动生成方案。</p><Button onClick={() => { setCreateChoiceOpen(false); openCreate() }}>进入配置</Button></div> },
        ]} />
      </Modal>

      <Modal
        className="agent-config-modal"
        centered
        title={editingId ? '配置 AI 应用' : '新建 AI 应用'}
        open={open}
        onCancel={() => { setOpen(false); setEditingId(undefined); form.resetFields() }}
        onOk={() => void create()}
        okText={editingId ? '保存配置' : applicationType === 'knowledge_qa' ? '创建并调试' : '创建应用'}
        width={900}
        confirmLoading={createAgent.isPending || updateAgent.isPending}
      >
        <Form form={form} layout="vertical" className="agent-form">
          <Form.Item name="applicationType" label="应用类型" rules={[{ required: true }]}>
            <Radio.Group
              className="application-type-selector"
              disabled={Boolean(editingId)}
              onChange={(event) => {
                const nextType = event.target.value as AIApplicationType
                form.setFieldValue('systemPrompt', applicationDefinitions[nextType].defaultPrompt)
              }}
            >
              {(Object.entries(applicationDefinitions) as Array<[AIApplicationType, ApplicationDefinition]>).map(([key, item]) => <Radio.Button key={key} value={key}><span style={{ color: item.color }}>{item.icon}</span><strong>{item.shortTitle}</strong></Radio.Button>)}
            </Radio.Group>
          </Form.Item>

          <div className="workflow-preview">
            <div><strong>{definition.title}工作流</strong><span>当前为标准流程，后端阶段将支持拖拽编排与节点级日志。</span></div>
            <div className="workflow-nodes">{definition.workflow.map((step, index) => <span key={step}><b>{index + 1}</b>{step}{index < definition.workflow.length - 1 && <i>→</i>}</span>)}</div>
          </div>

          <div className="form-two-col">
            <Form.Item name="name" label="应用名称" rules={[{ required: true, message: '请输入应用名称' }]}><Input placeholder={`例如：${definition.title}助手`} /></Form.Item>
            <Form.Item name="knowledgeBaseIds" label="绑定知识库" rules={[{ required: true, message: '请至少选择一个知识库' }]}><Select mode="multiple" optionFilterProp="label" placeholder="选择应用可以使用的知识库" options={knowledgeBases.map((item) => ({ value: item.id, label: item.name }))} /></Form.Item>
          </div>
          <Form.Item name="description" label="用途说明"><Input placeholder="说明应用面向的用户、业务范围和使用目标" /></Form.Item>
          <Form.Item name="systemPrompt" label="系统提示词"><TextArea rows={4} placeholder={definition.defaultPrompt} /></Form.Item>

          {applicationType === 'customer_service' && <div className="scenario-config-card"><strong>客服规则</strong><div className="form-two-col"><Form.Item name="welcomeMessage" label="欢迎语"><Input placeholder="您好，请问有什么可以帮您？" /></Form.Item><Form.Item name="unknownPolicy" label="知识不足时"><Select options={[{ value: 'clarify', label: '先追问澄清' }, { value: 'handoff', label: '直接转人工' }, { value: 'refuse', label: '说明暂时无法回答' }]} /></Form.Item></div><Form.Item name="handoffEnabled" label="启用人工转接" valuePropName="checked"><Switch /></Form.Item></div>}
          {applicationType === 'report_writer' && <div className="scenario-config-card"><strong>报告输出</strong><div className="form-three-col"><Form.Item name="reportTemplate" label="报告模板"><Select options={[{ value: 'business', label: '业务分析报告' }, { value: 'research', label: '研究报告' }, { value: 'summary', label: '材料汇总报告' }]} /></Form.Item><Form.Item name="outputFormat" label="导出格式"><Select options={[{ value: 'docx', label: 'Word（DOCX）' }, { value: 'pdf', label: 'PDF' }, { value: 'markdown', label: 'Markdown' }]} /></Form.Item><Form.Item name="citationRequired" label="强制事实引用" valuePropName="checked"><Switch /></Form.Item></div></div>}
          {applicationType === 'copywriter' && <div className="scenario-config-card"><strong>文案规则</strong><div className="form-three-col"><Form.Item name="brandTone" label="品牌语气"><Input placeholder="专业、克制、清晰" /></Form.Item><Form.Item name="channel" label="使用位置"><Select options={[{ value: 'web', label: 'Web 页面' }, { value: 'mobile', label: '移动端' }, { value: 'campaign', label: '活动页' }, { value: 'notification', label: '通知与提示' }]} /></Form.Item><Form.Item name="variants" label="候选版本数"><InputNumber min={1} max={10} /></Form.Item></div></div>}

          {role === 'admin' && <div className="form-two-col"><Form.Item name="llmModelConfigId" label="LLM 模型"><Select allowClear optionFilterProp="label" placeholder="使用系统默认 LLM" options={llmModels} /></Form.Item><Form.Item name="rerankModelConfigId" label="Rerank 模型"><Select allowClear optionFilterProp="label" placeholder="使用系统默认 Rerank" options={rerankModels} /></Form.Item></div>}
          <div className="form-three-col">
            <Form.Item name="recallCount" label="召回数量"><InputNumber min={1} max={100} /></Form.Item>
            <Form.Item name="resultCount" label="上下文片段数"><InputNumber min={1} max={20} /></Form.Item>
            <Form.Item name="useRerank" label="启用 Rerank" valuePropName="checked"><Switch /></Form.Item>
          </div>
          <div className="prototype-scope-note"><FileTextOutlined /> 当前阶段先确认应用类型、配置字段和工作流交互；审批、渠道接入、文档导出及拖拽编排将在后端方案确认后实现。</div>
        </Form>
      </Modal>
    </div>
  )
}
