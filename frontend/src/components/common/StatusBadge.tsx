import { Tag } from 'antd';
import {
  CheckCircleOutlined,
  CloseCircleOutlined,
  SyncOutlined,
  ExclamationCircleOutlined,
  MinusCircleOutlined,
} from '@ant-design/icons';

type StatusType = 'online' | 'offline' | 'processing' | 'error' | 'warning' | 'success';

interface StatusBadgeProps {
  status: StatusType;
  label?: string;
}

const statusConfig: Record<
  StatusType,
  { color: string; icon: React.ReactNode; defaultLabel: string }
> = {
  online: {
    color: 'success',
    icon: <CheckCircleOutlined />,
    defaultLabel: '在线',
  },
  offline: {
    color: 'default',
    icon: <MinusCircleOutlined />,
    defaultLabel: '离线',
  },
  processing: {
    color: 'processing',
    icon: <SyncOutlined spin />,
    defaultLabel: '处理中',
  },
  error: {
    color: 'error',
    icon: <CloseCircleOutlined />,
    defaultLabel: '错误',
  },
  warning: {
    color: 'warning',
    icon: <ExclamationCircleOutlined />,
    defaultLabel: '警告',
  },
  success: {
    color: 'success',
    icon: <CheckCircleOutlined />,
    defaultLabel: '成功',
  },
};

export default function StatusBadge({ status, label }: StatusBadgeProps) {
  const config = statusConfig[status];
  return (
    <Tag icon={config.icon} color={config.color}>
      {label || config.defaultLabel}
    </Tag>
  );
}
