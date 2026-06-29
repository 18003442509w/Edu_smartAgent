import { useEffect, useMemo } from 'react';
import { Card, Row, Col, Statistic, Progress, Typography, Alert, Badge, Tag } from 'antd';
import {
  DashboardOutlined, CheckCircleOutlined, SafetyOutlined, SmileOutlined,
  AlertOutlined, ThunderboltOutlined, RiseOutlined, UserOutlined,
  NodeIndexOutlined, ToolOutlined,
} from '@ant-design/icons';
import { useMetricsStore } from '@/stores/metricsStore';
import { useMetricsPolling } from '@/hooks/useMetricsPolling';
import MetricCard from '@/components/common/MetricCard';
import TrendChart from '@/components/charts/TrendChart';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';
import { METRICS_THRESHOLDS } from '@/utils/constants';
import { formatPercentage, formatNumber, formatDuration } from '@/utils/format';

const { Title } = Typography;

export default function MetricsDashboard() {
  const {
    dashboard, retrieval, quality, trends, evolution,
    isLoading, error,
    fetchDashboard, fetchRetrieval, fetchQuality, fetchTrends, fetchEvolution,
  } = useMetricsStore();

  useMetricsPolling(30000);

  useEffect(() => {
    fetchDashboard();
    fetchRetrieval();
    fetchQuality();
    fetchEvolution();
  }, [fetchDashboard, fetchRetrieval, fetchQuality, fetchEvolution]);

  useEffect(() => {
    fetchTrends('retrieval', 30);
  }, [fetchTrends]);

  const mrrValue = retrieval?.mrr != null ? (retrieval.mrr * 100) : null;
  const successRate = dashboard?.orchestrations?.success_rate != null
    ? dashboard.orchestrations.success_rate * 100
    : null;
  const accuracy = quality?.response_accuracy != null
    ? quality.response_accuracy * 100
    : null;
  const satisfaction = quality?.user_satisfaction != null
    ? quality.user_satisfaction * 100
    : null;

  const retrievalTrendData = useMemo(() => {
    if (!trends || !trends.trends) return [];
    const metrics = ['mrr', 'ndcg', 'recall', 'precision'];
    const allData: Record<string, unknown>[] = [];
    metrics.forEach((metric) => {
      const metricTrends = trends.trends[metric];
      if (Array.isArray(metricTrends)) {
        metricTrends.forEach((item) => {
          allData.push({
            date: item.recorded_at ? item.recorded_at.substring(0, 10) : '',
            value: typeof item.value === 'number' ? item.value * 100 : item.value,
            metric,
          });
        });
      }
    });
    return allData;
  }, [trends]) as Record<string, unknown>[];

  const agentTrendData = useMemo(() => {
    if (!trends || !trends.trends) return [];
    const metrics = ['agent_success_rate', 'agent_latency'];
    const allData: Record<string, unknown>[] = [];
    metrics.forEach((metric) => {
      const metricTrends = trends.trends[metric];
      if (Array.isArray(metricTrends)) {
        metricTrends.forEach((item) => {
          allData.push({
            date: item.recorded_at ? item.recorded_at.substring(0, 10) : '',
            value: metric === 'agent_success_rate' && typeof item.value === 'number'
              ? item.value * 100 : item.value,
            metric,
          });
        });
      }
    });
    return allData;
  }, [trends]) as Record<string, unknown>[];

  const userDistributionData = useMemo(() => {
    if (!dashboard?.users?.by_role) return [];
    return Object.entries(dashboard.users.by_role).map(([role, count]) => ({
      role,
      count,
    }));
  }, [dashboard]);

  return (
    <div className="p-6">
      <div className="mb-6">
        <Title level={4} className="!mb-1">
          <DashboardOutlined className="mr-2" />
          系统概览
        </Title>
      </div>

      {/* Top Metric Cards */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="MRR@10"
            value={mrrValue != null ? mrrValue.toFixed(1) : '-'}
            unit="%"
            gradient="primary"
            icon={<NodeIndexOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="任务成功率"
            value={successRate != null ? successRate.toFixed(1) : '-'}
            unit="%"
            gradient="success"
            icon={<CheckCircleOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="内容准确度"
            value={accuracy != null ? accuracy.toFixed(1) : '-'}
            unit="%"
            gradient="warning"
            icon={<SafetyOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="用户满意度"
            value={satisfaction != null ? satisfaction.toFixed(1) : '-'}
            unit="%"
            gradient="primary"
            icon={<SmileOutlined />}
            loading={isLoading}
          />
        </Col>
      </Row>

      {/* Trend Charts */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} lg={12}>
          <Card title="检索质量趋势" className="h-full">
            {retrievalTrendData.length > 0 ? (
              <TrendChart
                data={retrievalTrendData as Record<string, unknown>[]}
                xField="date"
                yField="value"
                height={300}
                smooth
              />
            ) : (
              <div className="flex items-center justify-center h-[300px]">
                {isLoading ? <LoadingSkeleton rows={3} /> : <EmptyState description="暂无趋势数据" />}
              </div>
            )}
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="智能体性能趋势" className="h-full">
            {agentTrendData.length > 0 ? (
              <TrendChart
                data={agentTrendData as Record<string, unknown>[]}
                xField="date"
                yField="value"
                height={300}
                smooth
              />
            ) : (
              <div className="flex items-center justify-center h-[300px]">
                {isLoading ? <LoadingSkeleton rows={3} /> : <EmptyState description="暂无趋势数据" />}
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* System Health */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} sm={12} lg={8}>
          <Card>
            <Statistic
              title={
                <span>
                  <AlertOutlined className="mr-1" />
                  活跃告警
                </span>
              }
              value={dashboard?.alerts?.active ?? 0}
              valueStyle={{
                color: (dashboard?.alerts?.active ?? 0) > 0 ? '#cf1322' : '#3f8600',
              }}
            />
            {(dashboard?.alerts?.active ?? 0) > 0 && (
              <Badge status="error" text="需要关注" className="mt-2" />
            )}
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8}>
          <Card>
            <Statistic
              title={
                <span>
                  <ThunderboltOutlined className="mr-1" />
                  平均延迟
                </span>
              }
              value={
                dashboard?.orchestrations?.avg_latency_ms != null
                  ? formatDuration(dashboard.orchestrations.avg_latency_ms)
                  : 'N/A'
              }
              valueStyle={{ color: '#1677ff' }}
            />
          </Card>
        </Col>
        <Col xs={24} sm={12} lg={8}>
          <Card>
            <Statistic
              title={
                <span>
                  <UserOutlined className="mr-1" />
                  总用户数
                </span>
              }
              value={dashboard?.users?.total ?? 0}
              valueStyle={{ color: '#1677ff' }}
            />
          </Card>
        </Col>
      </Row>

      {/* Evolution Stats + User Distribution */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={14}>
          <Card title="系统演进统计">
            {evolution ? (
              <Row gutter={[16, 16]}>
                <Col xs={24} sm={8}>
                  <Card size="small" className="text-center bg-blue-50">
                    <Statistic
                      title="迭代次数"
                      value={evolution.evolution_cycles ?? 0}
                      prefix={<RiseOutlined />}
                    />
                  </Card>
                </Col>
                <Col xs={24} sm={8}>
                  <Card size="small" className="text-center bg-green-50">
                    <Statistic
                      title="Skill优化数"
                      value={evolution.optimization_count ?? 0}
                      prefix={<ToolOutlined />}
                    />
                  </Card>
                </Col>
                <Col xs={24} sm={8}>
                  <Card size="small" className="text-center bg-amber-50">
                    <Statistic
                      title="趋势改善率"
                      value={
                        evolution.trend_improvement_pct != null
                          ? `${(evolution.trend_improvement_pct).toFixed(1)}%`
                          : 'N/A'
                      }
                      suffix={evolution.trend_improvement_pct != null
                        ? (evolution.trend_improvement_pct > 0
                          ? <span className="text-green-500 text-sm">↑</span>
                          : <span className="text-red-500 text-sm">↓</span>)
                        : undefined
                      }
                    />
                  </Card>
                </Col>
              </Row>
            ) : (
              <LoadingSkeleton rows={2} />
            )}
          </Card>
        </Col>
        <Col xs={24} lg={10}>
          <Card title="用户角色分布">
            {userDistributionData.length > 0 ? (
              <div className="space-y-3">
                {userDistributionData.map(({ role, count }) => (
                  <div key={role}>
                    <div className="flex justify-between text-sm mb-1">
                      <Tag color="blue">{role}</Tag>
                      <span>{formatNumber(count as number)}</span>
                    </div>
                    <Progress
                      percent={Math.round(
                        ((count as number) / (dashboard?.users?.total ?? 1)) * 100
                      )}
                      size="small"
                      showInfo={false}
                    />
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState description="暂无用户数据" />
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
