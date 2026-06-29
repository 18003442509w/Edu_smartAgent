import { useState, useEffect, useCallback } from 'react';
import {
  Select,
  Button,
  Tag,
  Typography,
  Statistic,
  Alert,
  Spin,
  Card,
  Progress,
} from 'antd';
import {
  AimOutlined,
  ReloadOutlined,
  CheckCircleFilled,
  MinusCircleOutlined,
  TrophyOutlined,
  ClockCircleOutlined,
  NodeIndexOutlined,
  BookOutlined,
  UserOutlined,
} from '@ant-design/icons';
import { getLearningPath } from '@/api/teaching';
import { useAuthStore } from '@/stores/authStore';
import { SUBJECT_LIST, ROLE_LABELS } from '@/utils/constants';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import type { LearningPathResponse } from '@/types/agent';

const { Text, Title } = Typography;

interface MilestoneItem {
  id: string;
  label: string;
  achieved: boolean;
  description?: string;
}

// ── Inline Learning Path Graph Visualization ─────────────────────
function LearningPathGraphVis({
  milestones,
  completedNodes,
  currentNodeId,
}: {
  milestones: MilestoneItem[];
  completedNodes: string[];
  currentNodeId: string | null;
}) {
  const completedSet = new Set(completedNodes || []);

  return (
    <div className="w-full h-full flex flex-col items-center justify-center p-8">
      <svg
        viewBox={`0 0 ${Math.max(milestones.length * 140, 400)} 300`}
        className="w-full max-w-3xl"
        style={{ maxHeight: '280px' }}
      >
        {/* Connecting lines */}
        {milestones.map((m, idx) => {
          if (idx === milestones.length - 1) return null;
          const x1 = 60 + idx * 140;
          const x2 = 60 + (idx + 1) * 140;
          const y = 160;
          const isLineCompleted = completedSet.has(m.id) && completedSet.has(milestones[idx + 1].id);
          return (
            <line
              key={`line-${idx}`}
              x1={x1}
              y1={y}
              x2={x2}
              y2={y}
              stroke={isLineCompleted ? '#22C55E' : '#E2E8F0'}
              strokeWidth={isLineCompleted ? 3 : 2}
              strokeDasharray={isLineCompleted ? 'none' : '6,4'}
            />
          );
        })}

        {/* Nodes */}
        {milestones.map((m, idx) => {
          const cx = 60 + idx * 140;
          const cy = 160;
          const isCompleted = completedSet.has(m.id);
          const isCurrent = m.id === currentNodeId;

          return (
            <g key={m.id}>
              {/* Connector line from center to label */}
              <line
                x1={cx}
                y1={cy - (isCompleted ? 40 : 38)}
                x2={cx}
                y2={cy - 65}
                stroke={isCompleted ? '#22C55E' : '#CBD5E1'}
                strokeWidth={1}
              />

              {/* Label background */}
              <rect
                x={cx - 50}
                y={cy - 95}
                width={100}
                height={26}
                rx={6}
                fill={
                  isCurrent
                    ? '#EEF2FF'
                    : isCompleted
                    ? '#F0FDF4'
                    : '#F8FAFC'
                }
                stroke={
                  isCurrent
                    ? '#4F46E5'
                    : isCompleted
                    ? '#22C55E'
                    : '#E2E8F0'
                }
                strokeWidth={1}
              />
              <text
                x={cx}
                y={cy - 78}
                textAnchor="middle"
                className="text-[11px]"
                fill={isCurrent ? '#4F46E5' : isCompleted ? '#166534' : '#94A3B8'}
                fontWeight={isCurrent ? 'bold' : 'normal'}
              >
                {m.label.length > 8 ? m.label.slice(0, 8) + '...' : m.label}
              </text>

              {/* Node circle */}
              <circle
                cx={cx}
                cy={cy}
                r={isCurrent ? 28 : 24}
                fill={
                  isCurrent
                    ? '#EEF2FF'
                    : isCompleted
                    ? '#F0FDF4'
                    : '#F8FAFC'
                }
                stroke={
                  isCurrent
                    ? '#4F46E5'
                    : isCompleted
                    ? '#22C55E'
                    : '#CBD5E1'
                }
                strokeWidth={isCurrent ? 3 : 2}
              />

              {/* Node icon or index */}
              {isCompleted ? (
                <text x={cx} y={cy + 6} textAnchor="middle" fontSize={18} fill="#22C55E">
                  ✓
                </text>
              ) : isCurrent ? (
                <text x={cx} y={cy + 6} textAnchor="middle" fontSize={14} fill="#4F46E5" fontWeight="bold">
                  {idx + 1}
                </text>
              ) : (
                <text x={cx} y={cy + 6} textAnchor="middle" fontSize={14} fill="#94A3B8">
                  {idx + 1}
                </text>
              )}

              {/* Pulse animation for current node */}
              {isCurrent && (
                <circle
                  cx={cx}
                  cy={cy}
                  r={28}
                  fill="none"
                  stroke="#4F46E5"
                  strokeWidth={1}
                  opacity={0.3}
                >
                  <animate
                    attributeName="r"
                    from={28}
                    to={38}
                    dur="2s"
                    repeatCount="indefinite"
                  />
                  <animate
                    attributeName="opacity"
                    from={0.3}
                    to={0}
                    dur="2s"
                    repeatCount="indefinite"
                  />
                </circle>
              )}
            </g>
          );
        })}
      </svg>

      {/* Legend */}
      <div className="flex items-center gap-4 mt-4 flex-wrap justify-center">
        <div className="flex items-center gap-1.5">
          <div className="w-3 h-3 rounded-full bg-green-500" />
          <Text className="text-xs text-slate-500">已完成</Text>
        </div>
        <div className="flex items-center gap-1.5">
          <div className="w-3 h-3 rounded-full border-2 border-indigo-500 bg-indigo-50" />
          <Text className="text-xs text-slate-500">当前节点</Text>
        </div>
        <div className="flex items-center gap-1.5">
          <div className="w-3 h-3 rounded-full border-2 border-slate-300 bg-slate-50" />
          <Text className="text-xs text-slate-500">待完成</Text>
        </div>
      </div>
    </div>
  );
}

// ── Main Page Component ──────────────────────────────────────────
export default function LearningPath() {
  const { user } = useAuthStore();

  const [subjectId, setSubjectId] = useState<number | null>(null);
  const [studentId, setStudentId] = useState<number | null>(null);
  const [pathData, setPathData] = useState<LearningPathResponse | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasLoaded, setHasLoaded] = useState(false);

  const isTeacherOrAdmin =
    user?.role === 'teacher' || user?.role === 'admin';

  // Parse milestones from path data
  const milestones: MilestoneItem[] = pathData?.milestones
    ? Object.entries(pathData.milestones as Record<string, unknown>).map(
        ([key, val]) => {
          const item = val as Record<string, unknown>;
          return {
            id: item?.id as string || key,
            label: (item?.label as string) || (item?.title as string) || key,
            achieved:
              pathData.completed_nodes?.includes(
                (item?.id as string) || key,
              ) ?? false,
            description: item?.description as string | undefined,
          };
        },
      )
    : [];

  const completedCount = pathData?.completed_nodes?.length ?? 0;
  const totalCount = milestones.length;
  const progressPercent =
    totalCount > 0 ? Math.round((completedCount / totalCount) * 100) : 0;

  // Estimate remaining time: 30 min per remaining node
  const remainingNodes = totalCount - completedCount;
  const estimatedMinutes = remainingNodes * 30;

  const fetchPath = useCallback(async () => {
    const currentStudent = studentId ?? user?.id;
    if (!subjectId || !currentStudent) return;

    setIsLoading(true);
    setError(null);

    try {
      const data = await getLearningPath(currentStudent, subjectId);
      setPathData(data);
      setHasLoaded(true);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '获取学习路径失败';
      setError(msg);
      setPathData(null);
    } finally {
      setIsLoading(false);
    }
  }, [subjectId, studentId, user?.id]);

  // Fetch when subject/student changes
  useEffect(() => {
    if (subjectId) {
      fetchPath();
    }
  }, [subjectId, studentId]); // eslint-disable-line react-hooks/exhaustive-deps

  const handleRefresh = () => {
    fetchPath();
  };

  return (
    <div className="h-full flex">
      {/* ── Left Sidebar ─────────────────────────────────────────── */}
      <div className="w-72 flex-shrink-0 border-r border-slate-200 bg-white flex flex-col overflow-y-auto">
        <div className="p-4 border-b border-slate-200">
          <Title level={5} className="!mb-3 !text-sm !font-semibold text-slate-700">
            学习路径
          </Title>

          {/* Subject selector */}
          <div className="mb-3">
            <Text className="text-xs text-slate-400 block mb-1">学科</Text>
            <Select
              placeholder="选择学科"
              value={subjectId}
              onChange={(v) => {
                setSubjectId(v);
                setPathData(null);
                setHasLoaded(false);
              }}
              className="w-full"
              options={SUBJECT_LIST.map((s) => ({
                value: s.id,
                label: s.name,
              }))}
            />
          </div>

          {/* Student selector (teacher/admin only) */}
          {isTeacherOrAdmin && (
            <div className="mb-3">
              <Text className="text-xs text-slate-400 block mb-1">学生</Text>
              <Select
                showSearch
                placeholder="选择学生（默认本人）"
                value={studentId}
                onChange={(v) => {
                  setStudentId(v);
                  setPathData(null);
                  setHasLoaded(false);
                }}
                allowClear
                className="w-full"
                filterOption={(input, option) =>
                  (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
                }
                options={[]}
                notFoundContent={
                  <Text className="text-xs text-slate-400">暂无学生数据</Text>
                }
              />
            </div>
          )}

          {/* User role indicator */}
          {user && (
            <div className="mb-3 flex items-center gap-2">
              <UserOutlined className="text-slate-400 text-xs" />
              <Text className="text-xs text-slate-400">
                {ROLE_LABELS[user.role] || user.role}: {user.real_name || user.username}
              </Text>
            </div>
          )}

          {/* Refresh button */}
          {subjectId && (
            <Button
              icon={<ReloadOutlined />}
              onClick={handleRefresh}
              loading={isLoading}
              block
              className="!rounded-lg"
            >
              刷新路径
            </Button>
          )}
        </div>

        {/* Milestone List */}
        <div className="flex-1 overflow-y-auto p-4">
          {!hasLoaded && !isLoading && subjectId && (
            <Text className="text-xs text-slate-400">
              加载中...
            </Text>
          )}

          {!subjectId && !isLoading && (
            <EmptyState description="请选择学科查看学习路径" />
          )}

          {subjectId && isLoading && (
            <div className="space-y-2">
              {[...Array(5)].map((_, i) => (
                <div
                  key={i}
                  className="h-10 bg-slate-100 rounded-lg animate-pulse"
                />
              ))}
            </div>
          )}

          {hasLoaded && milestones.length > 0 && (
            <div>
              <Text className="text-xs font-medium text-slate-500 block mb-3">
                知识点里程碑 ({completedCount}/{totalCount})
              </Text>
              <div className="space-y-2">
                {milestones.map((m, idx) => (
                  <div
                    key={m.id}
                    className={`flex items-center gap-3 p-2.5 rounded-lg border transition-colors ${
                      m.achieved
                        ? 'bg-green-50 border-green-200'
                        : m.id === pathData?.current_node_id
                        ? 'bg-indigo-50 border-indigo-300'
                        : 'bg-slate-50 border-slate-200'
                    }`}
                  >
                    <div className="flex-shrink-0">
                      {m.achieved ? (
                        <CheckCircleFilled className="text-green-500 text-lg" />
                      ) : m.id === pathData?.current_node_id ? (
                        <AimOutlined className="text-indigo-500 text-lg" />
                      ) : (
                        <MinusCircleOutlined className="text-slate-300 text-lg" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <Text
                        className={`text-sm block truncate ${
                          m.id === pathData?.current_node_id
                            ? 'font-semibold text-indigo-700'
                            : m.achieved
                            ? 'text-green-700'
                            : 'text-slate-500'
                        }`}
                      >
                        {m.label}
                      </Text>
                      {m.description && (
                        <Text
                          className="text-xs text-slate-400 block truncate"
                          ellipsis
                        >
                          {m.description}
                        </Text>
                      )}
                    </div>
                    <Tag
                      color={
                        m.achieved
                          ? 'green'
                          : m.id === pathData?.current_node_id
                          ? 'indigo'
                          : 'default'
                      }
                      className="text-[10px] flex-shrink-0"
                    >
                      {m.achieved
                        ? '已完成'
                        : m.id === pathData?.current_node_id
                        ? '进行中'
                        : '待学习'}
                    </Tag>
                  </div>
                ))}
              </div>
            </div>
          )}

          {hasLoaded && milestones.length === 0 && (
            <EmptyState description="该学科暂无学习路径数据" />
          )}
        </div>

        {/* Bottom Stats */}
        {hasLoaded && pathData && (
          <div className="p-4 border-t border-slate-200 space-y-3">
            <Card size="small">
              <Statistic
                title="完成进度"
                value={progressPercent}
                suffix="%"
                prefix={<TrophyOutlined />}
                valueStyle={{ fontSize: 20, color: '#4F46E5' }}
              />
              <Progress
                percent={progressPercent}
                showInfo={false}
                strokeColor="#4F46E5"
                size="small"
                className="mt-1"
              />
            </Card>

            <div className="grid grid-cols-2 gap-2">
              <Card size="small" className="text-center">
                <Statistic
                  title="已完成"
                  value={completedCount}
                  prefix={<CheckCircleFilled className="text-green-500" />}
                  valueStyle={{ fontSize: 18 }}
                />
              </Card>
              <Card size="small" className="text-center">
                <Statistic
                  title="剩余节点"
                  value={remainingNodes}
                  prefix={<NodeIndexOutlined className="text-orange-500" />}
                  valueStyle={{ fontSize: 18 }}
                />
              </Card>
            </div>

            {estimatedMinutes > 0 && (
              <div className="flex items-center gap-2 p-2 bg-blue-50 rounded-lg">
                <ClockCircleOutlined className="text-blue-500" />
                <Text className="text-xs text-blue-600">
                  预计剩余时间: {Math.ceil(estimatedMinutes / 60)} 小时{' '}
                  {estimatedMinutes % 60 > 0
                    ? `${estimatedMinutes % 60} 分钟`
                    : ''}
                </Text>
              </div>
            )}

            <div className="flex items-center gap-2 text-xs text-slate-400">
              <BookOutlined />
              <Text className="text-xs text-slate-400">
                状态: {pathData.status === 'active' ? '学习中' : pathData.status}
              </Text>
            </div>
          </div>
        )}
      </div>

      {/* ── Center: Graph Visualization ──────────────────────────── */}
      <div className="flex-1 flex flex-col overflow-hidden">
        {/* Header */}
        <div className="px-6 py-4 border-b border-slate-200 bg-white flex-shrink-0">
          <div className="flex items-center justify-between">
            <div>
              <Title level={4} className="!mb-0 !text-base">
                {subjectId
                  ? `${
                      SUBJECT_LIST.find((s) => s.id === subjectId)?.name || ''
                    } - 学习路径`
                  : '学习路径'}
              </Title>
              {pathData?.current_node_id && milestones.length > 0 && (
                <Text type="secondary" className="text-xs">
                  当前节点:{' '}
                  {milestones.find(
                    (m) => m.id === pathData.current_node_id,
                  )?.label || pathData.current_node_id}
                </Text>
              )}
            </div>
            {subjectId && (
              <Button
                icon={<ReloadOutlined />}
                onClick={handleRefresh}
                loading={isLoading}
                className="!rounded-lg"
              >
                刷新
              </Button>
            )}
          </div>
        </div>

        {/* Graph area */}
        <div className="flex-1 overflow-auto flex items-center justify-center p-4 bg-slate-50">
          {/* Error */}
          {error && (
            <Alert
              type="error"
              message="加载失败"
              description={error}
              showIcon
              closable
              onClose={() => setError(null)}
              className="w-full max-w-lg"
            />
          )}

          {/* Loading */}
          {isLoading && (
            <div className="text-center">
              <Spin size="large" tip="加载学习路径..." />
            </div>
          )}

          {/* Empty */}
          {!subjectId && !isLoading && !error && (
            <EmptyState description="请选择学科查看学习路径" />
          )}

          {/* Loading skeleton */}
          {subjectId && isLoading && !hasLoaded && (
            <LoadingSkeleton rows={6} />
          )}

          {/* Graph */}
          {hasLoaded && milestones.length > 0 && (
            <div className="w-full h-full">
              <LearningPathGraphVis
                milestones={milestones}
                completedNodes={pathData?.completed_nodes || []}
                currentNodeId={pathData?.current_node_id || null}
              />
            </div>
          )}

          {/* No milestones */}
          {hasLoaded && milestones.length === 0 && !error && (
            <EmptyState description="该学科暂无学习路径节点" />
          )}
        </div>
      </div>
    </div>
  );
}
