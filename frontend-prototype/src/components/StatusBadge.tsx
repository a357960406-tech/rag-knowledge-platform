import { Progress, Tag } from 'antd'
import { CheckCircleFilled, CloseCircleFilled, LoadingOutlined } from '@ant-design/icons'
import type { DocumentStatus } from '../types'

export function DocumentStatusBadge({ status, progress }: { status: DocumentStatus; progress?: number }) {
  if (status === 'ready') {
    return <Tag className="status-tag status-ready" icon={<CheckCircleFilled />}>已完成</Tag>
  }
  if (status === 'failed') {
    return <Tag className="status-tag status-failed" icon={<CloseCircleFilled />}>处理失败</Tag>
  }
  return (
    <div className="processing-cell">
      <Tag className="status-tag status-processing" icon={<LoadingOutlined spin />}>解析中</Tag>
      <Progress percent={progress ?? 0} showInfo={false} size="small" strokeColor="#635bff" />
    </div>
  )
}
