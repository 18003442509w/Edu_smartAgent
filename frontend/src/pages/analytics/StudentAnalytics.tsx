import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Tabs,
  Select,
  Card,
  Descriptions,
  Statistic,
  Row,
  Col,
  Tag,
  List,
  Timeline,
  Collapse,
  Alert,
  Progress,
  Typography,
} from 'antd';
import {
  UserOutlined,
  WarningOutlined,
  RiseOutlined,
  FallOutlined,
  TrophyOutlined,
  BookOutlined,
  BulbOutlined,
  CalendarOutlined,
} from '@ant-design/icons';
import type { TabsProps } from 'antd';

import { getStudentAnalytics } from '@/api/analytics';
import { listUsers } from '@/api/users';
import type { StudentAnalytics } from '@/types/education';
import type { UserResponse } from '@/types/api';
import TrendChart from '@/components/charts/TrendChart';
import RadarChart from '@/components/charts/RadarChart';
import HeatmapChart from '@/components/charts/HeatmapChart';
import MetricCard from '@/components/common/MetricCard';
import StatusBadge from '@/components/common/StatusBadge';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { useAuthStore } from '@/stores/authStore';
import { RISK_LEVEL_LABELS, RISK_LEVEL_COLORS } from '@/utils/constants';
import { formatDate, formatScore } from '@/utils/format';

const { Text, Title, Paragraph } = Typography;
const { Panel } = Collapse;

// ── Priority color mapping ───────────────────────────────────────
const PRIORITY_COLORS: Record<string, string> = {
  high: 'red',
  medium: 'orange',
  low: 'green',
};

const PRIORITY_LABELS: Record<string, string> = {
  high: '高优先级',
  medium: '中优先级',
  low: '低优先级',
};

const SEVERITY_COLORS: Record<string, string> = {
  high: 'red',
  medium: 'orange',
  low: 'green',
};

// ── Component ────────────────────────────────────────────────────
export default function StudentAnalyticsPage() {
  const { user, role } = useAuthStore();

  // ── State ──────────────────────────────────────────────────────
  const [students, setStudents] = useState<UserResponse[]>([]);
  const [selectedStudentId, setSelectedStudentId] = useState<number | null>(null);
  const [analytics, setAnalytics] = useState<StudentAnalytics | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [studentsLoading, setStudentsLoading] = useState(false);

  // ── Fetch student list ────────────────────────────────────────
  useEffect(() => {
    const fetchStudents = async () => {
      setStudentsLoading(true);
      try {
        const res = await listUsers({ role: 'student', page: 1, page_size: 100 });
        setStudents(res.items);
        // Set default: current user if student, otherwise first
        if (!selectedStudentId) {
          if (role === 'student' && user) {
            setSelectedStudentId(user.id);
          } else if (res.items.length > 0) {
            setSelectedStudentId(res.items[0].id);
          }
        }
      } catch {
        setError('获取学生列表失败');
      } finally {
        setStudentsLoading(false);
      }
    };
    fetchStudents();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Fetch analytics when student selected ──────────────────────
  useEffect(() => {
    if (!selectedStudentId) return;
    const fetchAnalytics = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await getStudentAnalytics(selectedStudentId);
        setAnalytics(data);
      } catch {
        setError('获取学生分析数据失败');
        setAnalytics(null);
      } finally {
        setLoading(false);
      }
    };
    fetchAnalytics();
  }, [selectedStudentId]);

  // ── Handlers ────────────────────────────────────────────────────
  const handleStudentChange = useCallback((value: number) => {
    setSelectedStudentId(value);
  }, []);

  const selectedStudent = useMemo(
    () => students.find((s) => s.id === selectedStudentId),
    [students, selectedStudentId],
  );

  // ── Computed radar data ────────────────────────────────────────
  const radarIndicators = useMemo(() => {
    if (!analytics?.overview.radar) return [];
    const maxScore = Math.max(...analytics.overview.radar.map((r) => r.score), 100);
    return analytics.overview.radar.map((r) => ({
      name: r.subject,
      max: maxScore,
    }));
  }, [analytics]);

  const radarData = useMemo(() => {
    if (!analytics?.overview.radar) return [];
    return [
      {
        name: analytics.student.real_name,
        value: analytics.overview.radar.map((r) => r.score),
      },
    ];
  }, [analytics]);

  // ── Computed heatmap data ──────────────────────────────────────
  const heatmapData = useMemo((): [number, number, number][] => {
    if (!analytics?.weaknesses) return [];
    const subjects = [...new Set(analytics.weaknesses.map((w) => w.subject))];
    const topics = [...new Set(analytics.weaknesses.map((w) => w.topic))];
    return analytics.weaknesses.map((w) => {
      const xi = subjects.indexOf(w.subject);
      const yi = topics.indexOf(w.topic);
      return [xi, yi, w.error_count] as [number, number, number];
    });
  }, [analytics]);

  const heatmapXLabels = useMemo(() => {
    if (!analytics?.weaknesses) return [];
    return [...new Set(analytics.weaknesses.map((w) => w.subject))];
  }, [analytics]);

  const heatmapYLabels = useMemo(() => {
    if (!analytics?.weaknesses) return [];
    return [...new Set(analytics.weaknesses.map((w) => w.topic))];
  }, [analytics]);

  // ── Score stats ─────────────────────────────────────────────────
  const scoreStats = useMemo(() => {
    if (!analytics?.overview.trend || analytics.overview.trend.length === 0) {
      return { avg: 0, max: 0, min: 0, count: 0 };
    }
    const values = analytics.overview.trend.map((t) => t.value);
    return {
      avg: values.reduce((a, b) => a + b, 0) / values.length,
      max: Math.max(...values),
      min: Math.min(...values),
      count: values.length,
    };
  }, [analytics]);

  // ── Growth milestones for Timeline ─────────────────────────────
  const milestoneItems = useMemo(() => {
    if (!analytics?.growth_report.milestones) return [];
    return analytics.growth_report.milestones
      .sort((a, b) => new Date(b.date).getTime() - new Date(a.date).getTime())
      .map((m) => ({
        color: m.score_change > 0 ? 'green' : m.score_change < 0 ? 'red' : 'gray',
        dot:
          m.score_change > 0 ? (
            <RiseOutlined style={{ fontSize: 14 }} />
          ) : m.score_change < 0 ? (
            <FallOutlined style={{ fontSize: 14 }} />
          ) : undefined,
        children: (
          <div>
            <div className="flex items-center gap-2">
              <Text strong>{m.description}</Text>
              <Tag
                color={m.score_change > 0 ? 'green' : m.score_change < 0 ? 'red' : 'default'}
              >
                {m.score_change > 0 ? '+' : ''}
                {formatScore(m.score_change)}
              </Tag>
            </div>
            <div className="text-xs text-slate-400 mt-1">{formatDate(m.date)}</div>
          </div>
        ),
      }));
  }, [analytics]);

  // ── Tab definitions ────────────────────────────────────────────
  const tabItems: TabsProps['items'] = useMemo(() => {
    if (!analytics) return [];

    return [
      {
        key: 'overview',
        label: (
          <span>
            <TrophyOutlined className="mr-1" />
            概览
          </span>
        ),
        children: (
          <div className="space-y-6">
            {/* Student info card */}
            <Card className="!rounded-xl shadow-sm">
              <Descriptions
                title={
                  <span className="text-lg font-semibold text-slate-800">
                    学生信息
                  </span>
                }
                column={{ xs: 1, sm: 2, md: 3 }}
                size="middle"
              >
                <Descriptions.Item label="姓名">
                  <Text strong>{analytics.student.real_name}</Text>
                </Descriptions.Item>
                <Descriptions.Item label="班级">
                  {analytics.student.class_name || '-'}
                </Descriptions.Item>
                <Descriptions.Item label="年级">
                  {analytics.student.grade ? `${analytics.student.grade}年级` : '-'}
                </Descriptions.Item>
              </Descriptions>
            </Card>

            {/* Trend chart */}
            <Card className="!rounded-xl shadow-sm" title="成绩趋势">
              <TrendChart
                data={analytics.overview.trend}
                xField="date"
                yField="value"
                smooth
                areaFill
                yLabel="分数"
                height={320}
              />
            </Card>

            {/* Radar chart */}
            <Card className="!rounded-xl shadow-sm" title="学科能力雷达图">
              {radarIndicators.length > 0 ? (
                <RadarChart
                  data={radarData}
                  indicators={radarIndicators}
                  height={360}
                  shape="polygon"
                  showValue
                />
              ) : (
                <EmptyState description="暂无雷达图数据" />
              )}
            </Card>

            {/* Score stats */}
            <Row gutter={[16, 16]}>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl shadow-sm text-center">
                  <Statistic
                    title="平均分"
                    value={formatScore(scoreStats.avg)}
                    prefix={<TrophyOutlined />}
                    valueStyle={{ color: '#3B82F6' }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl shadow-sm text-center">
                  <Statistic
                    title="最高分"
                    value={formatScore(scoreStats.max)}
                    prefix={<RiseOutlined />}
                    valueStyle={{ color: '#22C55E' }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl shadow-sm text-center">
                  <Statistic
                    title="最低分"
                    value={formatScore(scoreStats.min)}
                    prefix={<FallOutlined />}
                    valueStyle={{ color: '#EF4444' }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl shadow-sm text-center">
                  <Statistic
                    title="考试次数"
                    value={scoreStats.count}
                    prefix={<CalendarOutlined />}
                    valueStyle={{ color: '#8B5CF6' }}
                  />
                </Card>
              </Col>
            </Row>
          </div>
        ),
      },
      {
        key: 'weaknesses',
        label: (
          <span>
            <WarningOutlined className="mr-1" />
            薄弱点
          </span>
        ),
        children: (
          <div className="space-y-6">
            {/* Heatmap */}
            <Card className="!rounded-xl shadow-sm" title="薄弱知识点热力图">
              {heatmapData.length > 0 ? (
                <HeatmapChart
                  data={heatmapData}
                  xLabels={heatmapXLabels}
                  yLabels={heatmapYLabels}
                  height={380}
                  legendLabel="错误数"
                />
              ) : (
                <EmptyState description="暂无薄弱点数据" />
              )}
            </Card>

            {/* Weakness list */}
            <Card className="!rounded-xl shadow-sm" title="薄弱点详情">
              {analytics.weaknesses.length > 0 ? (
                <List
                  dataSource={analytics.weaknesses}
                  renderItem={(item, index) => (
                    <List.Item
                      key={index}
                      extra={
                        <Tag color={SEVERITY_COLORS[item.severity]}>
                          {item.severity === 'high'
                            ? '严重'
                            : item.severity === 'medium'
                              ? '中等'
                              : '轻微'}
                        </Tag>
                      }
                    >
                      <List.Item.Meta
                        title={
                          <span>
                            <Tag color="blue">{item.subject}</Tag>
                            <Text strong>{item.topic}</Text>
                          </span>
                        }
                        description={
                          <div>
                            <Text type="secondary">{item.description}</Text>
                            <br />
                            <Text type="secondary" className="text-xs">
                              错误次数: {item.error_count}
                            </Text>
                          </div>
                        }
                      />
                    </List.Item>
                  )}
                />
              ) : (
                <EmptyState description="暂无薄弱点数据" />
              )}
            </Card>
          </div>
        ),
      },
      {
        key: 'recommendations',
        label: (
          <span>
            <BulbOutlined className="mr-1" />
            建议
          </span>
        ),
        children: (
          <div className="space-y-4">
            {analytics.recommendations.length > 0 ? (
              <Row gutter={[16, 16]}>
                {analytics.recommendations.map((rec, index) => (
                  <Col xs={24} sm={12} lg={8} key={index}>
                    <Card
                      className="!rounded-xl shadow-sm h-full hover:shadow-md transition-shadow"
                      title={
                        <div className="flex items-center gap-2">
                          <Tag color={PRIORITY_COLORS[rec.priority]}>
                            {PRIORITY_LABELS[rec.priority]}
                          </Tag>
                          <Text strong>{rec.category}</Text>
                        </div>
                      }
                    >
                      <div className="space-y-3">
                        <Text>{rec.suggestion}</Text>
                        <div className="bg-blue-50 rounded-lg p-3 border border-blue-100">
                          <Text type="secondary" className="text-xs">
                            可执行步骤:
                          </Text>
                          <Paragraph
                            className="!mb-0 mt-1 text-sm"
                            style={{ color: '#1E40AF' }}
                          >
                            {rec.actionable}
                          </Paragraph>
                        </div>
                      </div>
                    </Card>
                  </Col>
                ))}
              </Row>
            ) : (
              <EmptyState description="暂无建议数据" />
            )}
          </div>
        ),
      },
      {
        key: 'growth',
        label: (
          <span>
            <RiseOutlined className="mr-1" />
            成长报告
          </span>
        ),
        children: (
          <div className="space-y-6">
            <Card className="!rounded-xl shadow-sm" title="成长里程碑">
              {milestoneItems.length > 0 ? (
                <Timeline items={milestoneItems} />
              ) : (
                <EmptyState description="暂无成长记录" />
              )}
            </Card>

            {analytics.growth_report.summary && (
              <Card className="!rounded-xl shadow-sm" title="成长总结">
                <Paragraph className="text-slate-700 leading-relaxed">
                  {analytics.growth_report.summary}
                </Paragraph>
              </Card>
            )}
          </div>
        ),
      },
    ];
  }, [analytics, radarIndicators, radarData, heatmapData, heatmapXLabels, heatmapYLabels, scoreStats, milestoneItems]);

  // ── Render ──────────────────────────────────────────────────────
  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Title level={3} className="!mb-1">
            学生分析
          </Title>
          <Text type="secondary">查看学生的综合学习分析报告</Text>
        </div>
        <Select
          showSearch
          placeholder="选择学生"
          value={selectedStudentId}
          onChange={handleStudentChange}
          loading={studentsLoading}
          filterOption={(input, option) =>
            (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
          }
          options={students.map((s) => ({
            value: s.id,
            label: `${s.real_name} (${s.student_number || s.username})`,
          }))}
          style={{ width: 280 }}
          size="large"
          notFoundContent={
            studentsLoading ? '加载中...' : '暂无学生数据'
          }
        />
      </div>

      {/* Error state */}
      {error && (
        <Alert
          message="加载失败"
          description={error}
          type="error"
          showIcon
          closable
          onClose={() => setError(null)}
        />
      )}

      {/* Loading state */}
      {loading && <LoadingSkeleton rows={6} />}

      {/* Empty / Content */}
      {!loading && !error && !selectedStudentId && (
        <EmptyState description="请选择学生查看分析" />
      )}

      {!loading && !error && analytics && (
        <>
          {/* Tabs */}
          <Tabs
            defaultActiveKey="overview"
            items={tabItems}
            size="large"
            className="bg-white rounded-xl shadow-sm p-4"
          />

          {/* Risk Assessment Panel */}
          <Collapse
            className="bg-white rounded-xl shadow-sm"
            expandIconPosition="end"
          >
            <Panel
              header={
                <div className="flex items-center gap-2">
                  <WarningOutlined
                    style={{
                      color: RISK_LEVEL_COLORS[analytics.risk_assessment.risk_level],
                      fontSize: 18,
                    }}
                  />
                  <Text strong>风险评估</Text>
                  <Tag color={RISK_LEVEL_COLORS[analytics.risk_assessment.risk_level]}>
                    {RISK_LEVEL_LABELS[analytics.risk_assessment.risk_level]}
                  </Tag>
                </div>
              }
              key="risk"
            >
              <div className="space-y-4">
                {/* Risk factors */}
                <div>
                  <Text strong className="block mb-2">
                    风险因素:
                  </Text>
                  <List
                    size="small"
                    dataSource={analytics.risk_assessment.factors}
                    renderItem={(factor) => (
                      <List.Item>
                        <WarningOutlined
                          className="mr-2"
                          style={{
                            color:
                              RISK_LEVEL_COLORS[analytics.risk_assessment.risk_level],
                          }}
                        />
                        {factor}
                      </List.Item>
                    )}
                  />
                </div>

                {/* Suggested interventions */}
                <div>
                  <Text strong className="block mb-2">
                    建议干预措施:
                  </Text>
                  <List
                    size="small"
                    dataSource={analytics.risk_assessment.suggested_interventions}
                    renderItem={(intervention, idx) => (
                      <List.Item>
                        <Tag color="blue" className="mr-2">
                          {idx + 1}
                        </Tag>
                        {intervention}
                      </List.Item>
                    )}
                  />
                </div>

                {/* Risk level bar */}
                <div>
                  <Text strong className="block mb-2">
                    风险等级:
                  </Text>
                  <Progress
                    percent={
                      analytics.risk_assessment.risk_level === 'high'
                        ? 80
                        : analytics.risk_assessment.risk_level === 'medium'
                          ? 50
                          : 20
                    }
                    strokeColor={
                      RISK_LEVEL_COLORS[analytics.risk_assessment.risk_level]
                    }
                    format={() =>
                      RISK_LEVEL_LABELS[analytics.risk_assessment.risk_level]
                    }
                  />
                </div>
              </div>
            </Panel>
          </Collapse>
        </>
      )}
    </div>
  );
}
