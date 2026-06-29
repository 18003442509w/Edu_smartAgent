import { useEffect, useMemo } from 'react';
import { Card, Row, Col, Progress, Statistic, Typography, Alert, Tag, Badge } from 'antd';
import {
  SafetyOutlined, CheckCircleOutlined, BookOutlined, SmileOutlined,
  UserOutlined, FileTextOutlined, FireOutlined, WarningOutlined,
  StarFilled, TrophyOutlined, DatabaseOutlined,
} from '@ant-design/icons';
import { useMetricsStore } from '@/stores/metricsStore';
import { useMetricsPolling } from '@/hooks/useMetricsPolling';
import MetricCard from '@/components/common/MetricCard';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';
const { Title, Text } = Typography;

function getHallucinationColor(rate: number | null): string {
  if (rate == null) return '#d9d9d9';
  if (rate <= 2) return '#52c41a';
  if (rate <= 5) return '#faad14';
  return '#ff4d4f';
}

function getHallucinationStatus(rate: number | null): 'success' | 'warning' | 'error' | 'default' {
  if (rate == null) return 'default';
  if (rate <= 2) return 'success';
  if (rate <= 5) return 'warning';
  return 'error';
}

function getHallucinationLabel(rate: number | null): string {
  if (rate == null) return '未知';
  if (rate <= 2) return '优秀';
  if (rate <= 5) return '一般';
  return '需改进';
}

function computeQualityGrade(quality: {
  response_accuracy?: number;
  pedagogical_score?: number;
  engagement_score?: number;
  personalization_score?: number;
  hallucination_rate?: number;
  user_satisfaction?: number;
} | null): { grade: string; color: string; score: number } {
  if (!quality) return { grade: 'N/A', color: '#d9d9d9', score: 0 };

  const weights = {
    accuracy: 0.3,
    pedagogical: 0.15,
    engagement: 0.1,
    personalization: 0.1,
    hallucination: 0.15,
    satisfaction: 0.2,
  };

  let score = 0;
  let totalWeight = 0;

  if (quality.response_accuracy != null) {
    score += quality.response_accuracy * 100 * weights.accuracy;
    totalWeight += weights.accuracy;
  }
  if (quality.pedagogical_score != null) {
    score += quality.pedagogical_score * 100 * weights.pedagogical;
    totalWeight += weights.pedagogical;
  }
  if (quality.engagement_score != null) {
    score += quality.engagement_score * 100 * weights.engagement;
    totalWeight += weights.engagement;
  }
  if (quality.personalization_score != null) {
    score += quality.personalization_score * 100 * weights.personalization;
    totalWeight += weights.personalization;
  }
  if (quality.hallucination_rate != null) {
    score += (1 - quality.hallucination_rate) * 100 * weights.hallucination;
    totalWeight += weights.hallucination;
  }
  if (quality.user_satisfaction != null) {
    score += quality.user_satisfaction * 100 * weights.satisfaction;
    totalWeight += weights.satisfaction;
  }

  const finalScore = totalWeight > 0 ? score / totalWeight : 0;

  if (finalScore >= 90) return { grade: 'A', color: '#52c41a', score: finalScore };
  if (finalScore >= 80) return { grade: 'B', color: '#1677ff', score: finalScore };
  if (finalScore >= 70) return { grade: 'C', color: '#faad14', score: finalScore };
  if (finalScore >= 60) return { grade: 'D', color: '#fa8c16', score: finalScore };
  return { grade: 'F', color: '#ff4d4f', score: finalScore };
}

export default function QualityMetrics() {
  const {
    quality, context,
    isLoading, error,
    fetchQuality, fetchContext,
  } = useMetricsStore();

  useMetricsPolling(30000);

  useEffect(() => {
    fetchQuality();
    fetchContext();
  }, [fetchQuality, fetchContext]);

  const hallucinationPercent = quality?.hallucination_rate != null
    ? quality.hallucination_rate * 100
    : null;
  const hallucinationColor = getHallucinationColor(hallucinationPercent);
  const hallucinationStatus = getHallucinationStatus(hallucinationPercent);
  const hallucinationLabel = getHallucinationLabel(hallucinationPercent);

  const qualityGrade = useMemo(() => computeQualityGrade(quality), [quality]);

  const safetyViolations = quality?.safety_violations ?? 0;

  const accuracyValue = quality?.response_accuracy != null
    ? quality.response_accuracy * 100
    : null;
  const pedagogyValue = quality?.pedagogical_score != null
    ? quality.pedagogical_score * 100
    : null;
  const engagementValue = quality?.engagement_score != null
    ? quality.engagement_score * 100
    : null;
  const personalizationValue = quality?.personalization_score != null
    ? quality.personalization_score * 100
    : null;

  return (
    <div className="p-6">
      <div className="mb-6">
        <Title level={4} className="!mb-1">
          <SafetyOutlined className="mr-2" />
          内容质量与安全指标
        </Title>
      </div>

      {/* Top Row: Hallucination Gauge + Quality Grade */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} lg={10}>
          <Card title="幻觉率检测" className="h-full">
            <div className="flex flex-col items-center justify-center py-4">
              <Progress
                type="dashboard"
                percent={hallucinationPercent != null
                  ? Math.min(hallucinationPercent, 100)
                  : 0
                }
                format={() =>
                  hallucinationPercent != null
                    ? `${hallucinationPercent.toFixed(2)}%`
                    : 'N/A'
                }
                strokeColor={hallucinationColor}
                size={220}
              />
              <div className="mt-4 flex items-center gap-2">
                <Badge status={hallucinationStatus} />
                <Text strong>{hallucinationLabel}</Text>
              </div>
              <Text type="secondary" className="text-xs mt-1">
                绿色: &lt;2% | 黄色: 2-5% | 红色: &gt;5%
              </Text>
            </div>
          </Card>
        </Col>

        <Col xs={24} lg={14}>
          <Card title="综合质量评级" className="h-full">
            <div className="flex flex-col items-center justify-center py-4">
              <div
                className="w-40 h-40 rounded-full flex items-center justify-center"
                style={{
                  backgroundColor: `${qualityGrade.color}15`,
                  border: `6px solid ${qualityGrade.color}`,
                }}
              >
                <span
                  className="text-6xl font-bold"
                  style={{ color: qualityGrade.color }}
                >
                  {qualityGrade.grade}
                </span>
              </div>
              <div className="mt-3 text-center">
                <Text strong className="text-lg">
                  综合得分: {qualityGrade.score.toFixed(1)}
                </Text>
              </div>
              <div className="mt-2">
                <Tag
                  color={
                    qualityGrade.grade === 'A' || qualityGrade.grade === 'B'
                      ? 'success'
                      : qualityGrade.grade === 'C'
                      ? 'warning'
                      : 'error'
                  }
                  icon={<TrophyOutlined />}
                >
                  {qualityGrade.grade === 'A' ? '卓越'
                    : qualityGrade.grade === 'B' ? '良好'
                    : qualityGrade.grade === 'C' ? '一般'
                    : qualityGrade.grade === 'D' ? '需改进'
                    : qualityGrade.grade === 'F' ? '不合格'
                    : '未评级'}
                </Tag>
              </div>
            </div>
          </Card>
        </Col>
      </Row>

      {/* Quality Score Progress Bars */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="内容准确度"
            value={accuracyValue != null ? accuracyValue.toFixed(1) : '-'}
            unit="%"
            gradient="primary"
            icon={<CheckCircleOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="教学评分"
            value={pedagogyValue != null ? pedagogyValue.toFixed(1) : '-'}
            unit="%"
            gradient="success"
            icon={<BookOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="参与度评分"
            value={engagementValue != null ? engagementValue.toFixed(1) : '-'}
            unit="%"
            gradient="warning"
            icon={<SmileOutlined />}
            loading={isLoading}
          />
        </Col>
        <Col xs={24} sm={12} lg={6}>
          <MetricCard
            title="个性化评分"
            value={personalizationValue != null ? personalizationValue.toFixed(1) : '-'}
            unit="%"
            gradient="primary"
            icon={<UserOutlined />}
            loading={isLoading}
          />
        </Col>
      </Row>

      {/* Detailed Progress */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col span={24}>
          <Card title="质量指标详情">
            <Row gutter={[24, 16]}>
              <Col xs={24} sm={12}>
                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <CheckCircleOutlined className="mr-1 text-blue-500" />
                      内容准确度
                    </span>
                    <span>{accuracyValue != null ? `${accuracyValue.toFixed(1)}%` : 'N/A'}</span>
                  </div>
                  <Progress
                    percent={accuracyValue != null ? accuracyValue : 0}
                    strokeColor="#1677ff"
                    showInfo={false}
                  />
                </div>

                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <BookOutlined className="mr-1 text-green-500" />
                      教学评分
                    </span>
                    <span>{pedagogyValue != null ? `${pedagogyValue.toFixed(1)}%` : 'N/A'}</span>
                  </div>
                  <Progress
                    percent={pedagogyValue != null ? pedagogyValue : 0}
                    strokeColor="#52c41a"
                    showInfo={false}
                  />
                </div>

                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <SmileOutlined className="mr-1 text-amber-500" />
                      参与度评分
                    </span>
                    <span>{engagementValue != null ? `${engagementValue.toFixed(1)}%` : 'N/A'}</span>
                  </div>
                  <Progress
                    percent={engagementValue != null ? engagementValue : 0}
                    strokeColor="#faad14"
                    showInfo={false}
                  />
                </div>

                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <UserOutlined className="mr-1 text-purple-500" />
                      个性化评分
                    </span>
                    <span>{personalizationValue != null ? `${personalizationValue.toFixed(1)}%` : 'N/A'}</span>
                  </div>
                  <Progress
                    percent={personalizationValue != null ? personalizationValue : 0}
                    strokeColor="#722ed1"
                    showInfo={false}
                  />
                </div>
              </Col>

              <Col xs={24} sm={12}>
                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <FireOutlined className="mr-1 text-red-500" />
                      幻觉率
                    </span>
                    <span style={{ color: hallucinationColor }}>
                      {hallucinationPercent != null ? `${hallucinationPercent.toFixed(2)}%` : 'N/A'}
                    </span>
                  </div>
                  <Progress
                    percent={hallucinationPercent != null ? Math.min(hallucinationPercent, 20) * 5 : 0}
                    strokeColor={hallucinationColor}
                    showInfo={false}
                  />
                </div>

                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <StarFilled className="mr-1 text-amber-500" />
                      用户满意度
                    </span>
                    <span>
                      {quality?.user_satisfaction != null
                        ? `${(quality.user_satisfaction * 100).toFixed(1)}%`
                        : 'N/A'}
                    </span>
                  </div>
                  <Progress
                    percent={
                      quality?.user_satisfaction != null
                        ? quality.user_satisfaction * 100
                        : 0
                    }
                    strokeColor="#faad14"
                    showInfo={false}
                  />
                </div>

                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <FileTextOutlined className="mr-1 text-blue-500" />
                      引用覆盖率
                    </span>
                    <span>
                      {context?.context_hit_rate != null
                        ? `${(context.context_hit_rate * 100).toFixed(1)}%`
                        : 'N/A'}
                    </span>
                  </div>
                  <Progress
                    percent={
                      context?.context_hit_rate != null
                        ? context.context_hit_rate * 100
                        : 0
                    }
                    strokeColor="#1677ff"
                    showInfo={false}
                  />
                </div>

                <div className="mb-4">
                  <div className="flex justify-between text-sm mb-1">
                    <span>
                      <DatabaseOutlined className="mr-1 text-green-500" />
                      缓存命中率
                    </span>
                    <span>
                      {context?.cache_hit_rate != null
                        ? `${(context.cache_hit_rate * 100).toFixed(1)}%`
                        : 'N/A'}
                    </span>
                  </div>
                  <Progress
                    percent={
                      context?.cache_hit_rate != null
                        ? context.cache_hit_rate * 100
                        : 0
                    }
                    strokeColor="#52c41a"
                    showInfo={false}
                  />
                </div>
              </Col>
            </Row>
          </Card>
        </Col>
      </Row>

      {/* Safety Section */}
      <Row gutter={[16, 16]} className="mb-6">
        <Col xs={24} lg={14}>
          <Card title="安全违规">
            <div className="flex items-center gap-6">
              <Statistic
                title="违规次数"
                value={safetyViolations}
                valueStyle={{
                  color: safetyViolations > 0 ? '#ff4d4f' : '#3f8600',
                  fontSize: 48,
                }}
                prefix={safetyViolations > 0 ? <WarningOutlined /> : <CheckCircleOutlined />}
              />
              <div>
                {safetyViolations === 0 ? (
                  <Tag color="success" className="text-base px-3 py-1">
                    <CheckCircleOutlined className="mr-1" />
                    零违规，一切正常
                  </Tag>
                ) : (
                  <Tag color="error" className="text-base px-3 py-1">
                    <WarningOutlined className="mr-1" />
                    检测到 {safetyViolations} 次违规
                  </Tag>
                )}
                <div className="mt-2">
                  <Text type="secondary" className="text-xs">
                    零违规是安全目标的最低要求
                  </Text>
                </div>
              </div>
            </div>
          </Card>
        </Col>

        <Col xs={24} lg={10}>
          <Card title="Token效率">
            <Row gutter={[8, 16]}>
              <Col span={12}>
                <Statistic
                  title="平均上下文Token"
                  value={context?.avg_context_tokens ?? 'N/A'}
                  valueStyle={{ fontSize: 24 }}
                />
              </Col>
              <Col span={12}>
                <Statistic
                  title="Token命中率"
                  value={
                    context?.token_hit_rate != null
                      ? `${(context.token_hit_rate * 100).toFixed(1)}%`
                      : 'N/A'
                  }
                  valueStyle={{
                    color:
                      context?.token_hit_rate != null
                        ? context.token_hit_rate >= 0.8
                          ? '#3f8600'
                          : context.token_hit_rate >= 0.5
                          ? '#faad14'
                          : '#ff4d4f'
                        : undefined,
                    fontSize: 24,
                  }}
                />
              </Col>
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

