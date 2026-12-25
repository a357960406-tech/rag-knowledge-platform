import React from 'react'
import ReactDOM from 'react-dom/client'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { ConfigProvider } from 'antd'
import zhCN from 'antd/locale/zh_CN'
import App from './App'
import './styles.css'

const queryClient = new QueryClient()

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <QueryClientProvider client={queryClient}>
      <ConfigProvider
        locale={zhCN}
        theme={{
          token: {
            colorPrimary: '#087fd5',
            colorInfo: '#087fd5',
            colorSuccess: '#0f9f7a',
            colorWarning: '#f59e0b',
            colorError: '#ef4444',
            borderRadius: 10,
            fontFamily: 'Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", "Microsoft YaHei", sans-serif',
            colorText: '#182230',
            colorTextSecondary: '#667085',
          },
          components: {
            Button: { controlHeight: 38, fontWeight: 600 },
            Input: { controlHeight: 38 },
            Select: { controlHeight: 38 },
            Table: { headerBg: '#f8fafc', headerColor: '#475467' },
          },
        }}
      >
        <App />
      </ConfigProvider>
    </QueryClientProvider>
  </React.StrictMode>,
)
