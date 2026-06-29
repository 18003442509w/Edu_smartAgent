import { useEffect, useMemo } from 'react';
import { Card, Row, Col, Progress, Statistic, Typography, Alert, Tag } from 'antd';
import {
  SearchOutlined, AimOutlined, CheckOutlined, FilterOutlined,
  DatabaseOutlined, ApiOutlined, NodeIndexOutlined, MergeCellsOutlined,
} from '@ant-design/icons';
import { useMetricsStore } from '@/stores/metricsStore';
import { useMetricsPolling } from '@/hooks/useMetricsPolling';
import MetricCard from '@/components/common/MetricCard';
import TrendChart from '@/components/charts/TrendChart';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';
import { formatPercentage } from '@/utils/format';

const { Title } = Typography;

const SOURCE_LABELS: Record<string, string> = {
  vector: '向量检索',
  keyword: '关键词检索',
  graph: '图谱检索',
  hybrid: '混合检索',
};

const SOURCE_ICONS: Record<string, React.ReactNode> = {
  vector: <NodeIndexOutlined />,
  keyword: <SearchOutlined />,
  graph: <MergeCellsOutlined />,
  hybrid: <ApiOutlined />,
};

export default function RetrievalMetrics() {
  const {
    retrieval, context, trends,
    isLoading, error,
    fetchRetrieval, fetchContext, fetchTrends,
  } = useMetricsStore();

  useMetricsPolling(30000);

  useEffect(() => {
    fetchRetrieval();
    fetchContext();
  }, [fetchRetrieval, fetchContext]);

  useEffect(() => {
    fetchTrends('retrieval', 30);
  }, [fetchTrends]);

  // Mock source distribution data (from dimensions or fallback)
  const sourceDistribution = useMemo(() => {
    const dimensions = retrieval && 'dimensions' in retrieval
      ? (retrieval as Record<string, unknown>).dimensions as Record<string, number> | undefined
      : undefined;
    if (dimensions) {
      const total = Object.values(dimensions).reduce((a: number, b: number) => a + b, 0);
      return Object.entries(dimensions).map(([key, val]) => ({
        source: key,
        label: SOURCE_LABELS[key] || key,
        icon: SOURCE_ICONS[key] || <DatabaseOutlined />,
        value: val as number,
        percent: total > 0 ? ((val as number) / total) * 100 : 0,
      }));
    }
    // Fallback: even distribution
    const keys = ['vector', 'keyword', 'graph', 'hybrid'];
    return keys.map((key) => ({
      source: key,
      label: SOURCE_LABELS[key] || key,
      icon: SOURCE_ICONS[key] || <DatabaseOutlined />,
      value: 25,
      percent: 25,
    }));
  }, [retrieval]);

  const trendData = useMemo(() => {
    if (!trends || !trends.trends) return [];
    const metrics = ['mrr', 'ndcg', 'recall', 'precision'];
    const allData: Record<string, unknown>[] = [];
    metrics.forEach((metric) => {
      const metricTrends = trends.trends[metric];
      if (Array.isArray(metricTrends)) {
        metricTrends.forEach((item) => {
          allData.push({
            date: item.recorded_at ? item.recorded_at.substring(0, 10) : '',
            value: typeof item.value === 'number' ? Number((item.value * 100).toFixed(2)) : item.value,
            metric: metric.toUpperCase(),
          });
        });
      }
    });
    return allData;
  }, [trends]) as Record<string, unknown>[];

  const contextMetrics = [
    {
      label: 'Token命中率',
      value: context?.token_hit_rate != null ? context.token_hit_rate * 100 : null,
      color: '#1677ff',
    },
    {
      label: '缓存命中率',
      value: context?.cache_hit_rate != null ? context.cache_hit_rate * 100 : null,
      color: '#52c41a',
    },
    {
      label: '上下文命中率',
      value: context?.context_hit_rate != null ? context.context_hit_rate * 100 : null,
      color: '#faad14',
    },
    {
      label: '平均上下文Token数',
      value: context?.avg_context_tokens,
      isNumber: true,
      color: '#722ed1',
    },
  ];

  return (
    <div className="p-6">
      <div className="mb-6">
        <Title level={4} className="!mb-1">
          <SearchOutlined className="mr-2" />
          检索质量指标
        </Title>
      </div>

      {/* Top Metric Cards */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="MRR"
            value={retrieval?.mrr != null ? formatPercentage(retrieval.mrr) : '-'}
            gradient="primary"
            icon={<AimOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="NDCG"
            value={retrieval?.ndcg != null ? formatPercentage(retrieval.ndcg) : '-'}
            gradient="success"
            icon={<CheckOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="Recall"
            value={retrieval?.recall != null ? formatPercentage(retrieval.recall) : '-'}
            gradient="warning"
            icon={<SearchOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="Precision"
            value={retrieval?.precision != null ? formatPercentage(retrieval.precision) : '-'}
            gradient="primary"
            icon={<FilterOutlined />}
            loading={isLoading}
          />
        </Col>
      </Row>

      {/* Trend Chart */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col span={24}>
          <Card title="检索指标趋势">
            {trendData.length > 0 ? (
              <TrendChart
                data={trendData as Record<string, unknown>[]}
                xField="date"
                yField="value"
                height={350}
                smooth
                yLabel="百分比 (%)"
              />
            ) : (
              <div className="flex items-center justify-center h-[350px]">
                {isLoading ? <LoadingSkeleton rows={4} /> : <EmptyState description="暂无趋势数据" />}
              </div>
            )}
          </Card>
        </Col>
      </Row>

      {/* Source Distribution + Context Metrics */}
      <Row gutter={[16, 16]}>
        <Col xs={24} lg={12}>
          <Card title="检索源分布">
            <div className="space-y-4">
              {sourceDistribution.map((item) => (
                <div key={item.source}>
                  <div className="flex items-center justify-between mb-1">
                    <span className="flex items-center gap-2">
                      {item.icon}
                      <span className="text-sm">{item.label}</span>
                    </span>
                    <Tag>{item.percent.toFixed(1)}%</Tag>
                  </div>
                  <Progress
                    percent={item.percent}
                    size="small"
                    strokeColor={
                      item.source === 'vector' ? '#1677ff'
                      : item.source === 'keyword' ? '#52c41a'
                      : item.source === 'graph' ? '#faad14'
                      : '#722ed1'
                    }
                    showInfo={false}
                  />
                </div>
              ))}
            </div>
          </Card>
        </Col>
        <Col xs={24} lg={12}>
          <Card title="上下文效率指标">
            <Row gutter={[16, 16]}>
              {contextMetrics.map((metric) => (
                <Col span={12} key={metric.label}>
                  <Card size="small" className="text-center">
                    <Statistic
                      title={metric.label}
                      value={
                        metric.value != null
                          ? metric.isNumber
                            ? metric.value
                            : `${(metric.value as number).toFixed(1)}%`
                          : 'N/A'
                      }
                      valueStyle={{ color: metric.color, fontSize: 24 }}
                    />
                  </Card>
                </Col>
              ))}
            </Row>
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
