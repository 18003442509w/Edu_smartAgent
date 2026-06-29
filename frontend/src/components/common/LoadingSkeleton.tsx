import { Skeleton } from 'antd';

interface LoadingSkeletonProps {
  rows?: number;
  avatar?: boolean;
  active?: boolean;
  title?: boolean;
}

export default function LoadingSkeleton({
  rows = 4,
  avatar = false,
  active = true,
  title = true,
}: LoadingSkeletonProps) {
  return (
    <div className="p-6">
      <Skeleton
        active={active}
        avatar={avatar}
        title={title}
        paragraph={{ rows }}
      />
    </div>
  );
}
