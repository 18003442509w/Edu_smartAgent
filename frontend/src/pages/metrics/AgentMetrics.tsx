import { useEffect, useMemo } from 'react';
import { Card, Row, Col, Statistic, List, Tag, Typography, Alert, Progress, Badge, Tooltip } from 'antd';
import {
  RobotOutlined, CheckCircleOutlined, ThunderboltOutlined, WarningOutlined,
  BarChartOutlined, ClockCircleOutlined, DashboardOutlined,
} from '@ant-design/icons';
import { useMetricsStore } from '@/stores/metricsStore';
import { useMetricsPolling } from '@/hooks/useMetricsPolling';
import MetricCard from '@/components/common/MetricCard';
import TrendChart from '@/components/charts/TrendChart';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';
import { AGENT_NAMES, AGENT_COLORS } from '@/utils/constants';
import { formatDuration } from '@/utils/format';

const { Title, Text } = Typography;

export default function AgentMetrics() {
  const {
    agents, trends,
    isLoading, error,
    fetchAgents, fetchTrends,
  } = useMetricsStore();

  useMetricsPolling(30000);

  useEffect(() => {
    fetchAgents();
  }, [fetchAgents]);

  useEffect(() => {
    fetchTrends('agent', 30);
  }, [fetchTrends]);

  const totalTasks = useMemo(() => {
    if (!agents?.agents) return 0;
    return agents.agents.reduce((sum: number, a) => sum + (a.total_tasks || 0), 0);
  }, [agents]);

  const overallSuccessRate = useMemo(() => {
    if (!agents?.agents || agents.agents.length === 0) return null;
    const totalSuccess = agents.agents.reduce((sum: number, a) => sum + (a.success_tasks || 0), 0);
    const total = agents.agents.reduce((sum: number, a) => sum + (a.total_tasks || 0), 0);
    return total > 0 ? (totalSuccess / total) * 100 : 0;
  }, [agents]);

  const avgLatency = useMemo(() => {
    if (!agents?.agents || agents.agents.length === 0) return null;
    const totalLatency = agents.agents.reduce((sum: number, a) => sum + (a.avg_latency_ms || 0), 0);
    return agents.agents.length > 0 ? totalLatency / agents.agents.length : 0;
  }, [agents]);

  // Bar chart data: agent success rates
  const agentSuccessData = useMemo(() => {
    if (!agents?.agents) return [];
    return agents.agents.map((a) => ({
      agent: AGENT_NAMES[a.agent_name] || a.agent_name || a.agent_id,
      successRate: a.total_tasks > 0 ? (a.success_tasks / a.total_tasks) * 100 : 0,
    }));
  }, [agents]);

  // Stacked bar / latency data
  const agentLatencyData = useMemo(() => {
    if (!agents?.agents) return [];
    return agents.agents.map((a) => ({
      agent: AGENT_NAMES[a.agent_name] || a.agent_name || a.agent_id,
      latency: a.avg_latency_ms || 0,
    }));
  }, [agents]);

  // Conflict rate trend
  const conflictTrendData = useMemo(() => {
    if (!trends || !trends.trends) return [];
    const conflictTrends = trends.trends['conflict_rate'];
    if (!Array.isArray(conflictTrends)) return [];
    return conflictTrends.map((item) => ({
      date: item.recorded_at ? item.recorded_at.substring(0, 10) : '',
      value: typeof item.value === 'number' ? Number((item.value * 100).toFixed(2)) : item.value,
    }));
  }, [trends]) as Record<string, unknown>[];

  // Agent utilization (tasks per agent for donut/pie)
  const utilizationData = useMemo(() => {
    if (!agents?.agents) return [];
    return agents.agents.map((a) => ({
      agent: AGENT_NAMES[a.agent_name] || a.agent_name || a.agent_id,
      tasks: a.total_tasks || 0,
    }));
  }, [agents]);

  return (
    <div className="p-6">
      <div className="mb-6">
        <Title level={4} className="!mb-1">
          <RobotOutlined className="mr-2" />
          智能体性能指标
        </Title>
      </div>

      {/* Top Summary Stats */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} sm={8}>
          <MetricCard
            title="总任务数"
            value={totalTasks}
            gradient="primary"
            icon={<BarChartOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={8}>
          <MetricCard
            title="整体成功率"
            value={overallSuccessRate != null ? overallSuccessRate.toFixed(1) : '-'}
            unit="%"
            gradient="success"
            icon={<CheckCircleOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={8}>
          <MetricCard
            title="平均延迟"
            value={avgLatency != null ? formatDuration(avgLatency) : '-'}
            gradient="warning"
            icon={<ThunderboltOutlined />}
            loading={isLoading}
          />
        </Col>
      </Row>

      {/* Agent Success Rate Chart */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} lg={12}>
          <Card title="智能体成功率">
            {agentSuccessData.length > 0 ? (
              <TrendChart
                data={agentSuccessData as Record<string, unknown>[]}
                xField="agent"
                yField="successRate"
                height={300}
                color={['#1677ff', '#52c41a', '#faad14', '#722ed1', '#eb2f96']}
              />
            ) : (
              <div className="flex items-center justify-center h-[300px]">
                {isLoading ? <LoadingSkeleton rows={3} /> : <EmptyState description="暂无数据" />}
              </div>
            )}
          </Card>
        </Col>

        {/* Agent Latency Chart */}
        <Col xs={24} lg={12}>
          <Card title="平均延迟分布">
            {agentLatencyData.length > 0 ? (
              <TrendChart
                data={agentLatencyData as Record<string, unknown>[]}
                xField="agent"
                yField="latency"
                height={300}
                color={['#1677ff', '#52c41a', '#faad14', '#722ed1', '#eb2f96']}
              />
            ) : (
              <div className="flex items-center justify-center h-[300px]">
                {isLoading ? <LoadingSkeleton rows={3} /> : <EmptyState description="暂无数据" />}
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* Conflict Rate Trend */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} lg={12}>
          <Card title="冲突率趋势">
            {conflictTrendData.length > 0 ? (
              <TrendChart
                data={conflictTrendData as Record<string, unknown>[]}
                xField="date"
                yField="value"
                height={300}
                smooth
                yLabel="冲突率 (%)"
              />
            ) : (
              <div className="flex items-center justify-center h-[300px]">
                {isLoading ? <LoadingSkeleton rows={3} /> : <EmptyState description="暂无趋势数据" />}
              </div>
            )}
          </Card>
        </Col>

        {/* Agent Utilization */}
        <Col xs={24} lg={12}>
          <Card title="智能体利用率">
            {utilizationData.length > 0 ? (
              <TrendChart
                data={utilizationData as Record<string, unknown>[]}
                xField="agent"
                yField="tasks"
                height={300}
                color={['#1677ff', '#52c41a', '#faad14', '#722ed1', '#eb2f96']}
              />
            ) : (
              <div className="flex items-center justify-center h-[300px]">
                {isLoading ? <LoadingSkeleton rows={3} /> : <EmptyState description="暂无数据" />}
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* Agent Details List */}
      <Row gutter={[16, 16]}>
        <Col span={24}>
          <Card title="智能体详情">
            {agents?.agents && agents.agents.length > 0 ? (
              <List
                dataSource={agents.agents}
                renderItem={(agent) => (
                  <List.Item>
                    <div className="w-full">
                      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 mb-2">
                        <div className="flex items-center gap-2">
                          <Tag color={AGENT_COLORS[agent.agent_name] || 'blue'}>
                            {AGENT_NAMES[agent.agent_name] || agent.agent_name || agent.agent_id}
                          </Tag>
                          <Badge
                            status={
                              agent.success_tasks > 0 && agent.total_tasks > 0
                                ? (agent.success_tasks / agent.total_tasks) >= 0.9
                                  ? 'success'
                                  : (agent.success_tasks / agent.total_tasks) >= 0.7
                                  ? 'warning'
                                  : 'error'
                                : 'default'
                            }
                          />
                        </div>
                        <div className="flex items-center gap-4">
                          <Tooltip title="路由次数">
                            <Tag icon={<DashboardOutlined />}>
                              路由: {agent.routed_count ?? 0}
                            </Tag>
                          </Tooltip>
                          {agent.conflict_count != null && agent.conflict_count > 0 && (
                            <Tooltip title="冲突次数">
                              <Tag color="red" icon={<WarningOutlined />}>
                                冲突: {agent.conflict_count}
                              </Tag>
                            </Tooltip>
                          )}
                        </div>
                      </div>
                      <Row gutter={16}>
                        <Col xs={12} sm={6}>
                          <Statistic
                            title="总任务"
                            value={agent.total_tasks ?? 0}
                            valueStyle={{ fontSize: 18 }}
                          />
                        </Col>
                        <Col xs={12} sm={6}>
                          <Statistic
                            title="成功任务"
                            value={agent.success_tasks ?? 0}
                            valueStyle={{ fontSize: 18, color: '#3f8600' }}
                          />
                        </Col>
                        <Col xs={12} sm={6}>
                          <Statistic
                            title="成功率"
                            value={
                              agent.total_tasks > 0
                                ? `${((agent.success_tasks / agent.total_tasks) * 100).toFixed(1)}%`
                                : 'N/A'
                            }
                            valueStyle={{ fontSize: 18 }}
                          />
                        </Col>
                        <Col xs={12} sm={6}>
                          <Statistic
                            title="平均延迟"
                            value={agent.avg_latency_ms != null ? formatDuration(agent.avg_latency_ms) : 'N/A'}
                            valueStyle={{ fontSize: 18 }}
                          />
                        </Col>
                      </Row>
                      <div className="mt-2">
                        <Progress
                          percent={
                            agent.total_tasks > 0
                              ? Math.round((agent.success_tasks / agent.total_tasks) * 100)
                              : 0
                          }
                          size="small"
                          strokeColor={
                            agent.total_tasks > 0
                              ? (agent.success_tasks / agent.total_tasks) >= 0.9
                                ? '#52c41a'
                                : (agent.success_tasks / agent.total_tasks) >= 0.7
                                ? '#faad14'
                                : '#ff4d4f'
                              : '#d9d9d9'
                          }
                        />
                      </div>
                    </div>
                  </List.Item>
                )}
              />
            ) : (
              <div className="py-8">
                {isLoading ? <LoadingSkeleton rows={4} /> : <EmptyState description="暂无智能体数据" />}
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* Error display */}
      {error && (
        <Alert
          message="数据加载出错"
          description={error}
          type="error"
          showIcon
          closable
          className="mt-4"
        />
      )}
    </div>
  );
}
