import { Empty, Button } from 'antd';
import { PlusOutlined } from '@ant-design/icons';

interface EmptyStateProps {
  description?: string;
  actionLabel?: string;
  onAction?: () => void;
  image?: React.ReactNode;
}

export default function EmptyState({
  description = '暂无数据',
  actionLabel,
  onAction,
  image,
}: EmptyStateProps) {
  return (
    <div className="flex flex-col items-center justify-center py-16">
      <Empty
        image={image || Empty.PRESENTED_IMAGE_SIMPLE}
        description={
          <span className="text-slate-400">{description}</span>
        }
      >
        {actionLabel && onAction && (
          <Button type="primary" icon={<PlusOutlined />} onClick={onAction}>
            {actionLabel}
          </Button>
        )}
      </Empty>
    </div>
  );
}
