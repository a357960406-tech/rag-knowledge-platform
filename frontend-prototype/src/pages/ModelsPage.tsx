import { useState } from 'react'
import {
  ApiOutlined,
  CheckCircleFilled,
  CloudServerOutlined,
  EyeInvisibleOutlined,
  EyeOutlined,
  LinkOutlined,
  PlusOutlined,
  SafetyCertificateOutlined,
  ThunderboltOutlined,
} from '@ant-design/icons'
import { Alert, Button, Card, Form, Input, message, Modal, Select, Space, Switch, Table, Tag } from 'antd'
import { PageHeader } from '../components/PageHeader'
import { useCreateModel, useModels, useTestModel } from '../hooks/useApi'
import type { CreateModelInput, ModelConfig } from '../types'

export function ModelsPage() {
  const [modalOpen, setModalOpen] = useState(false)
  const [revealKey, setRevealKey] = useState(false)
  const [provider, setProvider] = useState<CreateModelInput['provider']>('tongyi')
  const [toast, contextHolder] = message.useMessage()
  const [form] = Form.useForm()
  const { data: models = [] } = useModels()
  const createModel = useCreateModel()
  const testModel = useTestModel()

  const runModelTest = (key: string) => {
    testModel.mutate(key, { onSuccess: () => {
      toast.success('连通性测试成功，模型响应正常')
    }, onError: (error) => toast.error(error instanceof Error ? error.message : '模型连通性测试失败') })
  }

  const saveModel = async () => {
    try {
      const values = await form.validateFields()
      await createModel.mutateAsync({ ...values, provider })
      form.resetFields()
      setModalOpen(false)
      toast.success('模型配置已保存')
    } catch (error) {
      if (error instanceof Error) toast.error(error.message)
    }
  }

  const columns = [
    { title: '配置名称', dataIndex: 'name', key: 'name', render: (name: string, row: ModelConfig) => <div className="model-name"><span className={`model-type-icon model-${row.type.toLowerCase()}`}>{row.type === 'LLM' ? 'L' : row.type === 'Embedding' ? 'E' : row.type === 'Rerank' ? 'R' : 'O'}</span><div><strong>{name}</strong><span>{row.provider}</span></div></div> },
    { title: '类型', dataIndex: 'type', key: 'type', width: 130, render: (value: string) => <Tag>{value}</Tag> },
    { title: '模型 ID', dataIndex: 'modelId', key: 'modelId', render: (value: string) => <code className="model-id">{value}</code> },
    { title: '状态', dataIndex: 'status', key: 'status', width: 150, render: (value: ModelConfig['status']) => value === 'connected' ? <Tag className="health-tag healthy" icon={<CheckCircleFilled />}>连接正常</Tag> : <Tag>等待测试</Tag> },
    { title: '默认', dataIndex: 'isDefault', key: 'isDefault', width: 90, render: (value: boolean) => <Switch size="small" checked={value} /> },
    { title: '', key: 'action', width: 180, align: 'right' as const, render: (_: unknown, row: ModelConfig) => <Space><Button loading={testModel.isPending && testModel.variables === row.key} icon={<ThunderboltOutlined />} onClick={() => runModelTest(row.key)}>测试</Button><Button type="text">编辑</Button></Space> },
  ]

  return (
    <div className="page-container models-page">
      {contextHolder}
      <PageHeader eyebrow="MODEL SERVICES" title="模型配置" description="统一管理 LLM、Embedding、Rerank 与云端 OCR 服务。" actions={<Button type="primary" icon={<PlusOutlined />} onClick={() => setModalOpen(true)}>新增模型配置</Button>} />
      <Alert type="info" showIcon icon={<SafetyCertificateOutlined />} message="密钥安全说明" description="连接后端时，密钥只会提交给服务端加密保存；离线演示模式会直接丢弃输入内容。接口读取配置时仅返回脱敏结果。" />
      <div className="provider-grid">
        <Card bordered={false} className="provider-card active"><div className="provider-logo tongyi">通</div><div><strong>通义百炼</strong><span>LLM · Embedding · Rerank · OCR</span></div><Tag className="health-tag healthy" icon={<CheckCircleFilled />}>已配置</Tag></Card>
        <Card bordered={false} className="provider-card"><div className="provider-logo openrouter">OR</div><div><strong>OpenRouter</strong><span>统一接入多家 LLM</span></div><Tag className="health-tag healthy" icon={<CheckCircleFilled />}>已配置</Tag></Card>
        <Card bordered={false} className="provider-card"><div className="provider-logo aihubmix">AI</div><div><strong>AIHubMix</strong><span>LLM · Embedding · Rerank</span></div><Tag>未配置</Tag></Card>
      </div>
      <Card bordered={false} className="panel-card model-table-card" title={<div><strong>模型实例</strong><span>业务模块通过实例名称引用模型</span></div>} extra={<Select defaultValue="all" options={[{ value: 'all', label: '全部类型' }, { value: 'llm', label: 'LLM' }, { value: 'embedding', label: 'Embedding' }, { value: 'rerank', label: 'Rerank' }, { value: 'ocr', label: 'OCR' }]} />}>
        <Table rowKey="key" columns={columns} dataSource={models} pagination={false} />
      </Card>

      <Modal title="新增模型配置" open={modalOpen} onCancel={() => setModalOpen(false)} width={620} okText="保存配置" cancelText="取消" confirmLoading={createModel.isPending} onOk={() => void saveModel()}>
        <Form form={form} layout="vertical" className="modal-form" initialValues={{ type: 'llm' }}>
          <Form.Item label="服务商" required><div className="provider-select">{[
            { key: 'tongyi', label: '通义百炼', mark: '通' }, { key: 'openrouter', label: 'OpenRouter', mark: 'OR' }, { key: 'aihubmix', label: 'AIHubMix', mark: 'AI' },
          ].map((item) => <button type="button" className={provider === item.key ? 'active' : ''} key={item.key} onClick={() => setProvider(item.key as CreateModelInput['provider'])}><i>{item.mark}</i><span>{item.label}</span></button>)}</div></Form.Item>
          <Form.Item name="name" label="配置名称" rules={[{ required: true, message: '请输入配置名称' }]}><Input placeholder="例如：默认对话模型" /></Form.Item>
          <div className="form-two-col"><Form.Item name="type" label="模型类型" rules={[{ required: true }]}><Select options={[{ value: 'llm', label: 'LLM' }, { value: 'embedding', label: 'Embedding' }, { value: 'rerank', label: 'Rerank' }, { value: 'ocr', label: 'OCR' }]} /></Form.Item><Form.Item name="modelId" label="模型 ID" rules={[{ required: true, message: '请输入模型 ID' }]}><Input placeholder="qwen-plus" /></Form.Item></div>
          <Form.Item name="baseUrl" label="API Base URL"><Input prefix={<LinkOutlined />} placeholder={provider === 'tongyi' ? 'https://dashscope.aliyuncs.com/compatible-mode/v1' : 'https://api.example.com/v1'} /></Form.Item>
          <Form.Item name="apiKey" label="API Key" rules={[{ required: true, message: '请输入 API Key' }]}><Input prefix={<ApiOutlined />} type={revealKey ? 'text' : 'password'} placeholder="sk-••••••••••••••••" suffix={<Button type="text" size="small" icon={revealKey ? <EyeInvisibleOutlined /> : <EyeOutlined />} onClick={() => setRevealKey(!revealKey)} />} /></Form.Item>
          <div className="secure-hint"><CloudServerOutlined /><span>保存后将立即执行一次轻量连通性测试。</span></div>
        </Form>
      </Modal>
    </div>
  )
}
