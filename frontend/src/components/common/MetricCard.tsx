import { Card } from 'antd';
import { ArrowUpOutlined, ArrowDownOutlined } from '@ant-design/icons';
import clsx from 'clsx';

interface MetricCardProps {
  title: string;
  value: string | number;
  unit?: string;
  trend?: 'up' | 'down';
  change?: number;
  changeLabel?: string;
  gradient?: 'primary' | 'success' | 'warning' | 'danger';
  icon?: React.ReactNode;
  loading?: boolean;
}

const gradientClasses: Record<string, string> = {
  primary: 'gradient-bg',
  success: 'gradient-bg-success',
  warning: 'gradient-bg-warning',
  danger: 'gradient-bg-danger',
};

export default function MetricCard({
  title,
  value,
  unit,
  trend,
  change,
  changeLabel,
  gradient = 'primary',
  icon,
  loading = false,
}: MetricCardProps) {
  return (
    <Card
      loading={loading}
      className="!rounded-xl overflow-hidden border-0 shadow-sm hover:shadow-md transition-shadow"
      bodyStyle={{ padding: 0 }}
    >
      <div className={clsx('p-5 text-white', gradientClasses[gradient])}>
        <div className="flex items-center justify-between mb-3">
          <span className="text-sm font-medium opacity-90">{title}</span>
          {icon && <span className="text-xl opacity-80">{icon}</span>}
        </div>
        <div className="flex items-baseline gap-1">
          <span className="text-3xl font-bold">{value}</span>
          {unit && <span className="text-sm opacity-80">{unit}</span>}
        </div>
      </div>
      {(trend || change !== undefined) && (
        <div className="px-5 py-3 flex items-center gap-2">
          {trend === 'up' ? (
            <ArrowUpOutlined className="text-emerald-500" />
          ) : trend === 'down' ? (
            <ArrowDownOutlined className="text-red-500" />
          ) : null}
          {change !== undefined && (
            <span
              className={clsx('text-sm font-semibold', {
                'text-emerald-500': trend === 'up',
                'text-red-500': trend === 'down',
                'text-slate-500': !trend,
              })}
            >
              {change > 0 ? '+' : ''}
              {change}%
            </span>
          )}
          {changeLabel && (
            <span className="text-xs text-slate-400">{changeLabel}</span>
          )}
        </div>
      )}
    </Card>
  );
}
