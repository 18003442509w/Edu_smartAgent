import { useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import { Card, Table, Typography, Skeleton, Tag } from 'antd';
import {
  BookOutlined,
  TeamOutlined,
  CheckCircleOutlined,
  HeartOutlined,
  FileTextOutlined,
  TrophyOutlined,
  MonitorOutlined,
  RightOutlined,
} from '@ant-design/icons';
import { useAuthStore } from '@/stores/authStore';
import { useMetricsStore } from '@/stores/metricsStore';
import { useMetricsPolling } from '@/hooks/useMetricsPolling';
import MetricCard from '@/components/common/MetricCard';
import StatusBadge from '@/components/common/StatusBadge';
import EmptyState from '@/components/common/EmptyState';
import { ROLE_LABELS } from '@/utils/constants';
import { formatDate, clamp } from '@/utils/format';

const { Title, Text } = Typography;

// ── Quick Action Card ────────────────────────────────────────────

interface QuickAction {
  title: string;
  description: string;
  path: string;
  icon: React.ReactNode;
  color: string;
  bgClass: string;
}

const quickActions: QuickAction[] = [
  {
    title: '开始教学',
    description: '启动智能教学会话',
    path: '/teaching/session',
    icon: <BookOutlined />,
    color: '#4F46E5',
    bgClass: 'bg-indigo-50',
  },
  {
    title: '上传笔记',
    description: '上传并结构化笔记',
    path: '/notes/upload',
    icon: <FileTextOutlined />,
    color: '#22C55E',
    bgClass: 'bg-emerald-50',
  },
  {
    title: '查看成绩',
    description: '浏览学生成绩数据',
    path: '/scores/list',
    icon: <TrophyOutlined />,
    color: '#F59E0B',
    bgClass: 'bg-amber-50',
  },
  {
    title: '系统指标',
    description: '查看系统运行指标',
    path: '/metrics/dashboard',
    icon: <MonitorOutlined />,
    color: '#7C3AED',
    bgClass: 'bg-purple-50',
  },
];

// ── Mock Recent Activity ─────────────────────────────────────────

interface ActivityItem {
  key: string;
  time: string;
  action: string;
  status: 'success' | 'processing' | 'warning' | 'error';
}

const mockActivities: ActivityItem[] = [
  { key: '1', time: '10:32:15', action: '教学智能体完成了一次知识讲解', status: 'success' },
  { key: '2', time: '10:28:41', action: '笔记智能体生成结构化笔记', status: 'success' },
  { key: '3', time: '10:15:09', action: '分析智能体完成学生评估报告', status: 'success' },
  { key: '4', time: '09:58:22', action: '多智能体协作任务编排完成', status: 'success' },
  { key: '5', time: '09:45:11', action: '成绩批量导入处理中', status: 'processing' },
  { key: '6', time: '09:32:07', action: '知识图谱关系构建', status: 'processing' },
  { key: '7', time: '09:18:54', action: '学生预警规则触发检查', status: 'warning' },
  { key: '8', time: '09:05:33', action: '网络波动导致数据同步延迟', status: 'warning' },
  { key: '9', time: '08:52:18', action: '外部API连接超时重试', status: 'error' },
  { key: '10', time: '08:30:00', action: '系统启动自检完成', status: 'success' },
];

// ── Activity Table Columns ───────────────────────────────────────

const activityColumns = [
  {
    title: '时间',
    dataIndex: 'time',
    key: 'time',
    width: 120,
    render: (time: string) => (
      <Text className="text-slate-500 text-sm font-mono">{time}</Text>
    ),
  },
  {
    title: '操作',
    dataIndex: 'action',
    key: 'action',
    render: (action: string) => (
      <Text className="text-slate-700 text-sm">{action}</Text>
    ),
  },
  {
    title: '状态',
    dataIndex: 'status',
    key: 'status',
    width: 100,
    render: (status: ActivityItem['status']) => <StatusBadge status={status} />,
  },
];

// ── Dashboard Page ───────────────────────────────────────────────

export default function DashboardPage() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  const dashboard = useMetricsStore((s) => s.dashboard);
  const isLoading = useMetricsStore((s) => s.isLoading);

  // Start polling for metrics updates
  useMetricsPolling();

  // ── Computed Metrics ─────────────────────────────────────────

  const metrics = useMemo(() => {
    if (!dashboard) {
      return {
        todaySessions: null as number | null,
        activeStudents: null as number | null,
        successRate: null as string | null,
        successRateTrend: 'up' as 'up' | 'down',
        healthScore: null as string | null,
        healthGradient: 'success' as 'primary' | 'success' | 'warning' | 'danger',
      };
    }

    const todaySessions = Math.round(dashboard.orchestrations.total_last_7d / 7);
    const activeStudents = dashboard.users.by_role.student ?? 0;
    const successRateValue = dashboard.orchestrations.success_rate * 100;
    const successRate = `${successRateValue.toFixed(1)}%`;
    const successRateTrend = successRateValue >= 90 ? 'up' as const : 'down' as const;

    const healthRaw = 100 - dashboard.alerts.active * 10;
    const healthClamped = clamp(healthRaw, 0, 100);
    const healthScore = `${healthClamped}%`;
    const healthGradient = dashboard.alerts.active > 3
      ? ('danger' as const)
      : ('success' as const);

    return {
      todaySessions,
      activeStudents,
      successRate,
      successRateTrend,
      healthScore,
      healthGradient,
    };
  }, [dashboard]);

  // ── Today's Date ────────────────────────────────────────────

  const today = useMemo(() => formatDate(new Date(), 'YYYY年M月D日 dddd'), []);

  // ── Render ──────────────────────────────────────────────────

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6 animate-fade-in">
      {/* Welcome Section */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-center gap-3">
          <div>
            <Title level={3} className="!mb-1 !text-slate-800">
              欢迎回来，{user?.real_name ?? '用户'}
            </Title>
            <Text className="text-slate-500 text-sm">{today}</Text>
          </div>
          {user?.role && (
            <Tag
              color="indigo"
              className="!rounded-lg !px-3 !py-0.5 !text-xs !font-medium ml-1"
            >
              {ROLE_LABELS[user.role] ?? user.role}
            </Tag>
          )}
        </div>
        <div className="flex items-center gap-2">
          <div className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
          <Text className="text-slate-400 text-xs">系统运行中</Text>
        </div>
      </div>

      {/* Statistics Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <MetricCard
          title="今日会话数"
          value={metrics.todaySessions ?? '--'}
          unit="次"
          trend={metrics.todaySessions !== null ? 'up' : undefined}
          change={metrics.todaySessions !== null ? 12 : undefined}
          changeLabel="较昨日"
          gradient="primary"
          icon={<BookOutlined />}
          loading={isLoading && dashboard === null}
        />
        <MetricCard
          title="活跃学生数"
          value={metrics.activeStudents ?? '--'}
          unit="人"
          trend={metrics.activeStudents !== null ? 'up' : undefined}
          change={metrics.activeStudents !== null ? 8 : undefined}
          changeLabel="较上周"
          gradient="success"
          icon={<TeamOutlined />}
          loading={isLoading && dashboard === null}
        />
        <MetricCard
          title="任务成功率"
          value={metrics.successRate ?? '--'}
          trend={metrics.successRateTrend}
          change={
            metrics.successRate !== null
              ? parseFloat(metrics.successRate) > 90 ? 5 : -3
              : undefined
          }
          changeLabel="较上周"
          gradient="warning"
          icon={<CheckCircleOutlined />}
          loading={isLoading && dashboard === null}
        />
        <MetricCard
          title="系统健康度"
          value={metrics.healthScore ?? '--'}
          gradient={metrics.healthGradient}
          icon={<HeartOutlined />}
          loading={isLoading && dashboard === null}
        />
      </div>

      {/* Quick Actions */}
      <Card
        className="!rounded-xl border-0 shadow-sm"
        title={<Text strong>快捷操作</Text>}
        bodyStyle={{ padding: '16px 24px 24px' }}
      >
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          {quickActions.map((action) => (
            <div
              key={action.path}
              onClick={() => navigate(action.path)}
              className="flex items-center gap-4 p-4 rounded-xl border border-slate-100
                         cursor-pointer transition-all duration-200 hover:shadow-md
                         hover:border-slate-200 hover:-translate-y-0.5 bg-white"
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === 'Enter' || e.key === ' ') navigate(action.path);
              }}
            >
              <div
                className={`w-10 h-10 rounded-xl flex items-center justify-center flex-shrink-0 ${action.bgClass}`}
                style={{ color: action.color }}
              >
                <span className="text-lg">{action.icon}</span>
              </div>
              <div className="flex-1 min-w-0">
                <div className="font-semibold text-slate-800 text-sm">
                  {action.title}
                </div>
                <div className="text-slate-400 text-xs mt-0.5">
                  {action.description}
                </div>
              </div>
              <RightOutlined className="text-slate-300 text-xs flex-shrink-0" />
            </div>
          ))}
        </div>
      </Card>

      {/* Recent Activity */}
      <Card
        className="!rounded-xl border-0 shadow-sm"
        title={<Text strong>最近动态</Text>}
        bodyStyle={{ padding: '0 24px 24px' }}
      >
        {isLoading && dashboard === null ? (
          <div className="py-6 space-y-3">
            <Skeleton active paragraph={{ rows: 1 }} />
            <Skeleton active paragraph={{ rows: 1 }} />
            <Skeleton active paragraph={{ rows: 1 }} />
            <Skeleton active paragraph={{ rows: 1 }} />
            <Skeleton active paragraph={{ rows: 1 }} />
          </div>
        ) : mockActivities.length === 0 ? (
          <EmptyState description="暂无活动记录" />
        ) : (
          <Table
            columns={activityColumns}
            dataSource={mockActivities}
            pagination={false}
            showHeader
            size="middle"
            className="recent-activity-table"
            rowKey="key"
            onRow={() => ({
              className: 'hover:bg-slate-50 transition-colors',
            })}
          />
        )}
      </Card>
    </div>
  );
}
