import { useMemo, useState } from 'react'
import type { ReactNode } from 'react'
import {
  AppstoreOutlined,
  BarChartOutlined,
  BookOutlined,
  BulbOutlined,
  CloudServerOutlined,
  DatabaseOutlined,
  MenuOutlined,
  RobotOutlined,
  ReadOutlined,
  SettingOutlined,
  UserOutlined,
  SafetyCertificateOutlined,
} from '@ant-design/icons'
import { Avatar, Button, Dropdown, Layout, Select, Tooltip } from 'antd'
import type { MenuProps } from 'antd'
import type { PageKey, Role } from './types'
import { KnowledgeOverview } from './pages/KnowledgeOverview'
import { ChatPage } from './pages/ChatPage'
import { KnowledgePage } from './pages/KnowledgePage'
import { ModelsPage } from './pages/ModelsPage'
import { ObservabilityPage } from './pages/ObservabilityPage'
import type { ObservationSection } from './pages/ObservabilityPage'
import { AgentsPage } from './pages/AgentsPage'
import { ToolsPage } from './pages/ToolsPage'
import { InsightsPage } from './pages/InsightsPage'
import { AccessSimulation, personas } from './pages/AccessSimulation'
import type { Persona } from './pages/AccessSimulation'
import { useApiRuntime } from './hooks/useApi'
import { api } from './services/api'
import { recordDemoActivity } from './services/demoActivity'

const { Sider, Content } = Layout

const roleLabels: Record<Role, string> = {
  admin: '管理员',
  manager: '知识库管理人员',
  user: '使用者',
}

const roleDescriptions: Record<Role, string> = {
  admin: '全局配置与运营监测',
  manager: '维护知识与检索质量',
  user: '使用知识问答',
}

export default function App() {
  const [role, setRole] = useState<Role>(() => api.getRole())
  const [persona, setPersona] = useState<Persona>('owner')
  const [page, setPage] = useState<PageKey>('overview')
  const [selectedKnowledgeId, setSelectedKnowledgeId] = useState('kb-product')
  const [openKnowledgeDetail, setOpenKnowledgeDetail] = useState(false)
  const [selectedAgentId, setSelectedAgentId] = useState<string>()
  const [agentToConfigure, setAgentToConfigure] = useState<string>()
  const [usePublished, setUsePublished] = useState(false)
  const [logSection, setLogSection] = useState<ObservationSection>('overview')
  const apiStatus = useApiRuntime()
  const refreshHome = () => window.location.assign(window.location.pathname)

  const visiblePage = useMemo<PageKey>(() => {
    if (role === 'user' && page !== 'overview' && page !== 'agents' && page !== 'chat' && page !== 'knowledge' && page !== 'access-demo') return 'agents'
    if (role === 'manager' && (page === 'models' || page === 'logs')) return 'overview'
    return page
  }, [page, role])

  const switchRole = (nextRole: Role) => {
    recordDemoActivity(personas[persona].name, roleLabels[role], '切换系统角色', roleLabels[nextRole])
    api.setRole(nextRole)
    setRole(nextRole)
    if (nextRole === 'user') setPage('overview')
    if (nextRole === 'manager' && (page === 'models' || page === 'logs' || page === 'access-demo')) setPage('overview')
  }

  const roleItems: MenuProps['items'] = (Object.keys(roleLabels) as Role[]).map((key) => ({
    key,
    label: (
      <div className="role-option">
        <span className="role-option-title">{roleLabels[key]}</span>
        <span>{roleDescriptions[key]}</span>
      </div>
    ),
    icon: key === 'admin' ? <SettingOutlined /> : key === 'manager' ? <DatabaseOutlined /> : <UserOutlined />,
  }))

  type NavigationItem = { key: PageKey; icon: ReactNode; label: string }
  const primaryItems: NavigationItem[] = role === 'user'
    ? [
        { key: 'overview', icon: <AppstoreOutlined />, label: '知识概览' },
        { key: 'knowledge', icon: <BookOutlined />, label: '知识库' },
        { key: 'agents', icon: <RobotOutlined />, label: '应用' },
      ]
    : [
        { key: 'overview', icon: <AppstoreOutlined />, label: '知识概览' },
        { key: 'knowledge', icon: <BookOutlined />, label: '知识库' },
        { key: 'agents', icon: <RobotOutlined />, label: '应用' },
        { key: 'insights', icon: <BarChartOutlined />, label: '看板' },
      ]

  const systemItems: NavigationItem[] = role === 'admin'
    ? [
        { key: 'logs', icon: <ReadOutlined />, label: '可观测' },
        { key: 'access-demo', icon: <SafetyCertificateOutlined />, label: '权限演示' },
        { key: 'models', icon: <CloudServerOutlined />, label: '模型' },
      ]
    : []

  const renderPage = () => {
    switch (visiblePage) {
      case 'chat':
        return <ChatPage role={role} agentId={selectedAgentId} usePublished={usePublished} />
      case 'agents':
        return <AgentsPage role={role} openAgentId={agentToConfigure} onAgentOpened={() => setAgentToConfigure(undefined)} onOpenTools={() => setPage('tools')} onDebug={(agentId) => { setUsePublished(false); setSelectedAgentId(agentId); setPage('chat') }} />
      case 'knowledge':
        return (
          <KnowledgePage
            role={role}
            selectedId={selectedKnowledgeId}
            onSelect={setSelectedKnowledgeId}
            openSelected={openKnowledgeDetail}
            onOpenAgent={(agentId) => { setAgentToConfigure(agentId); setPage('agents') }}
          />
        )
      case 'tools':
        return <ToolsPage onNavigate={setPage} />
      case 'insights':
        return <InsightsPage onNavigate={setPage} />
      case 'models':
        return <ModelsPage />
      case 'access-demo':
        return <AccessSimulation persona={persona} onPersonaChange={(value) => { recordDemoActivity(personas[persona].name, roleLabels[role], '切换模拟人员', personas[value].name); setPersona(value) }} />
      case 'logs':
        return <ObservabilityPage key={logSection} initialSection={logSection} />
      default:
        return <KnowledgeOverview role={role} onHome={refreshHome} onNavigate={(next) => { if (next === 'knowledge') setOpenKnowledgeDetail(false); setPage(next) }} onOpenKnowledge={(id) => { setSelectedKnowledgeId(id); setOpenKnowledgeDetail(true); setPage('knowledge') }} onCases={() => { setLogSection('cases'); setPage('logs') }} onLogs={() => { setLogSection('conversations'); setPage('logs') }} />
    }
  }

  const handleMenu = ({ key }: { key: string }) => { if (key === 'knowledge') setOpenKnowledgeDetail(false); const target = [...primaryItems, ...systemItems].find((item) => item.key === key); if (target) recordDemoActivity(personas[persona].name, roleLabels[role], '访问页面', target.label); setPage(key as PageKey) }

  return (
    <Layout className="app-shell">
      <Sider width={76} trigger={null} className="app-sider reference-rail">
        <button className="rail-brand" aria-label="刷新并返回首页" onClick={refreshHome}><BulbOutlined /></button>
        <nav className="rail-navigation" aria-label="主导航">
          {primaryItems.map((item) => <button key={item.key} className={`rail-item ${(['chat', 'tools'].includes(visiblePage) ? 'agents' : visiblePage) === item.key ? 'active' : ''}`} aria-current={(['chat', 'tools'].includes(visiblePage) ? 'agents' : visiblePage) === item.key ? 'page' : undefined} onClick={() => handleMenu({key:item.key})}>{item.icon}<span>{item.label}</span></button>)}
        </nav>
        <div className="rail-bottom">
          {systemItems.map((item) => <button key={item.key} className={`rail-item ${visiblePage === item.key ? 'active' : ''}`} aria-current={visiblePage === item.key ? 'page' : undefined} onClick={() => { if (item.key === 'logs') setLogSection('overview'); handleMenu({ key: item.key }) }}>{item.icon}<span>{item.label}</span></button>)}
          <Tooltip title={apiStatus.state === 'online' ? '后端已连接' : apiStatus.state === 'offline' ? '后端未连接' : '正在连接后端'} placement="right"><span className={`rail-connection api-${apiStatus.state}`} aria-label={apiStatus.state === 'online' ? '后端已连接' : '后端连接状态'} /></Tooltip>
          <Dropdown menu={{ items: roleItems, selectedKeys: [role], onClick: ({ key }) => switchRole(key as Role) }} trigger={['click']} placement="topRight">
            <button className="rail-role" aria-label={`切换当前角色：${roleLabels[role]}`}><Avatar size={34} className={`role-avatar role-${role}`} icon={role === 'admin' ? <SettingOutlined /> : role === 'manager' ? <DatabaseOutlined /> : <UserOutlined />} /></button>
          </Dropdown>
        </div>
      </Sider>

      <Layout className="main-layout">
        <header className="topbar">
          <Dropdown menu={{ items: [...primaryItems, ...systemItems], selectedKeys: [visiblePage], onClick: handleMenu }} trigger={['click']}>
            <Button type="text" className="mobile-menu-button" icon={<MenuOutlined />} aria-label="打开工作空间导航" />
          </Dropdown>
          <button type="button" className="mobile-brand" onClick={refreshHome} aria-label="刷新并返回首页">RAG 知识中台</button>
          <div className="topbar-spacer" />
          <Tooltip title={apiStatus.state === 'online' ? `已连接 ${apiStatus.baseUrl}` : apiStatus.state === 'offline' ? `${apiStatus.lastError ?? '后端不可用'}，请检查后端服务` : '当前使用本地 Mock 数据'}>
            <div className={`prototype-badge api-${apiStatus.state}`}><span /> {apiStatus.state === 'online' ? '后端已连接' : apiStatus.state === 'checking' ? '正在连接后端' : apiStatus.state === 'offline' ? '后端未连接' : 'Mock 演示'}</div>
          </Tooltip>
          <Dropdown
            menu={{ items: roleItems, selectedKeys: [role], onClick: ({ key }) => switchRole(key as Role) }}
            trigger={['click']}
            placement="bottomRight"
          >
            <button className="role-switcher" aria-label="切换当前角色">
              <Avatar size={32} className={`role-avatar role-${role}`} icon={role === 'admin' ? <SettingOutlined /> : role === 'manager' ? <DatabaseOutlined /> : <UserOutlined />} />
              <div><strong>{roleLabels[role]}</strong><span>{roleDescriptions[role]}</span></div>
            </button>
          </Dropdown>
        </header>
        {apiStatus.state === 'offline' && (
          <div className="offline-banner">
            后端服务暂时不可用，真实数据和操作可能无法使用。请检查服务，页面会自动重试连接。
          </div>
        )}
        <Content className={`app-content page-${visiblePage}`}><div className="persona-toolbar"><span>模拟人员</span><Select aria-label="切换模拟人员" value={persona} onChange={(value: Persona) => { recordDemoActivity(personas[persona].name, roleLabels[role], '切换模拟人员', personas[value].name); setPersona(value); setPage('access-demo') }} options={(Object.keys(personas) as Persona[]).map((value) => ({ value, label: personas[value].name }))} /><Button type="link" onClick={() => setPage('access-demo')}>查看模拟权限</Button><span className="persona-toolbar-note">演示模式 · 不限制真实访问</span></div>{renderPage()}</Content>
      </Layout>
    </Layout>
  )
}
