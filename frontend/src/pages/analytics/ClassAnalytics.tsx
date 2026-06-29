import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Select,
  Table,
  Card,
  Row,
  Col,
  List,
  Tag,
  Progress,
  Alert,
  Avatar,
  Typography,
} from 'antd';
import {
  TrophyOutlined,
  WarningOutlined,
  RiseOutlined,
  FallOutlined,
  TeamOutlined,
  BarChartOutlined,
  UserOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';

import { getClassAnalytics } from '@/api/analytics';
import { getClasses } from '@/api/users';
import type { ClassAnalytics } from '@/types/education';
import type { ClassResponse } from '@/types/api';
import TrendChart from '@/components/charts/TrendChart';
import MetricCard from '@/components/common/MetricCard';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { SUBJECT_LIST } from '@/utils/constants';
import { formatScore, formatPercentage } from '@/utils/format';

const { Text, Title } = Typography;

// ── Ranking table column interface ───────────────────────────────
interface RankingRecord {
  rank: number;
  student_id: number;
  student_name: string;
  score: number;
}

// ── Weakness table interface ─────────────────────────────────────
interface WeaknessRecord {
  topic: string;
  error_rate: number;
  student_count: number;
}

// ── Comparison interface ─────────────────────────────────────────
interface ComparisonRecord {
  metric: string;
  class_value: number;
  grade_value: number;
}

// ── Component ────────────────────────────────────────────────────
export default function ClassAnalyticsPage() {
  // ── State ──────────────────────────────────────────────────────
  const [classes, setClasses] = useState<ClassResponse[]>([]);
  const [selectedClassId, setSelectedClassId] = useState<number | null>(null);
  const [selectedSubjectId, setSelectedSubjectId] = useState<number | undefined>(
    undefined,
  );
  const [analytics, setAnalytics] = useState<ClassAnalytics | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [classesLoading, setClassesLoading] = useState(false);

  // ── Fetch classes ──────────────────────────────────────────────
  useEffect(() => {
    const fetchClasses = async () => {
      setClassesLoading(true);
      try {
        const data = await getClasses({});
        setClasses(data);
        if (!selectedClassId && data.length > 0) {
          setSelectedClassId(data[0].id);
        }
      } catch {
        setError('获取班级列表失败');
      } finally {
        setClassesLoading(false);
      }
    };
    fetchClasses();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Fetch analytics ────────────────────────────────────────────
  useEffect(() => {
    if (!selectedClassId) return;
    const fetchAnalytics = async () => {
      setLoading(true);
      setError(null);
      try {
        const data = await getClassAnalytics(selectedClassId, selectedSubjectId);
        setAnalytics(data);
      } catch {
        setError('获取班级分析数据失败');
        setAnalytics(null);
      } finally {
        setLoading(false);
      }
    };
    fetchAnalytics();
  }, [selectedClassId, selectedSubjectId]);

  // ── Handlers ────────────────────────────────────────────────────
  const handleClassChange = useCallback((value: number) => {
    setSelectedClassId(value);
  }, []);

  const handleSubjectChange = useCallback(
    (value: number | undefined) => {
      setSelectedSubjectId(value);
    },
    [],
  );

  // ── Ranking table columns ──────────────────────────────────────
  const rankingColumns = useMemo<ColumnsType<RankingRecord>>(
    () => [
      {
        title: '排名',
        dataIndex: 'rank',
        key: 'rank',
        width: 80,
        align: 'center',
        render: (rank: number) => {
          if (rank === 1) return <TrophyOutlined style={{ color: '#F59E0B', fontSize: 18 }} />;
          if (rank === 2) return <Text style={{ color: '#9CA3AF', fontWeight: 700 }}>2</Text>;
          if (rank === 3) return <Text style={{ color: '#D97706', fontWeight: 700 }}>3</Text>;
          return <Text type="secondary">{rank}</Text>;
        },
        sorter: (a, b) => a.rank - b.rank,
        defaultSortOrder: 'ascend',
      },
      {
        title: '学生姓名',
        dataIndex: 'student_name',
        key: 'student_name',
        render: (name: string) => (
          <div className="flex items-center gap-2">
            <Avatar size="small" icon={<UserOutlined />} />
            <Text strong>{name}</Text>
          </div>
        ),
      },
      {
        title: '分数',
        dataIndex: 'score',
        key: 'score',
        align: 'center',
        render: (score: number) => (
          <Text
            strong
            style={{
              color: score >= 90 ? '#22C55E' : score >= 60 ? '#3B82F6' : '#EF4444',
            }}
          >
            {formatScore(score)}
          </Text>
        ),
        sorter: (a, b) => a.score - b.score,
      },
    ],
    [],
  );

  // ── Weakness table columns ─────────────────────────────────────
  const weaknessColumns = useMemo<ColumnsType<WeaknessRecord>>(
    () => [
      {
        title: '知识点',
        dataIndex: 'topic',
        key: 'topic',
        render: (topic: string) => <Text strong>{topic}</Text>,
      },
      {
        title: '错误率',
        dataIndex: 'error_rate',
        key: 'error_rate',
        width: 200,
        render: (rate: number) => (
          <Progress
            percent={Math.round(rate * 100)}
            size="small"
            strokeColor={
              rate > 0.5 ? '#EF4444' : rate > 0.3 ? '#F59E0B' : '#22C55E'
            }
            format={(p) => `${p}%`}
          />
        ),
        sorter: (a, b) => a.error_rate - b.error_rate,
      },
      {
        title: '受影响学生数',
        dataIndex: 'student_count',
        key: 'student_count',
        width: 130,
        align: 'center',
        render: (count: number) => (
          <Text
            style={{
              color: count > 10 ? '#EF4444' : count > 5 ? '#F59E0B' : '#22C55E',
            }}
          >
            {count}
          </Text>
        ),
      },
    ],
    [],
  );

  // ── Computed subject select options ────────────────────────────
  const subjectOptions = useMemo(
    () => [
      { value: undefined as unknown as number, label: '全部科目' },
      ...SUBJECT_LIST.map((s) => ({ value: s.id, label: s.name })),
    ],
    [],
  );

  // ── Grade comparison data ──────────────────────────────────────
  const comparisonItems = useMemo(() => {
    if (!analytics?.comparison_with_grade) return [];
    return analytics.comparison_with_grade;
  }, [analytics]);

  // ── Render ──────────────────────────────────────────────────────
  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Title level={3} className="!mb-1">
            班级分析
          </Title>
          <Text type="secondary">查看班级整体学习数据与统计分析</Text>
        </div>
        <div className="flex gap-3">
          <Select
            placeholder="选择班级"
            value={selectedClassId}
            onChange={handleClassChange}
            loading={classesLoading}
            options={classes.map((c) => ({
              value: c.id,
              label: `${c.name} (${c.grade}年级)`,
            }))}
            style={{ width: 220 }}
            size="large"
          />
          <Select
            placeholder="选择科目"
            value={selectedSubjectId as number}
            onChange={handleSubjectChange}
            options={subjectOptions}
            style={{ width: 160 }}
            size="large"
            allowClear
          />
        </div>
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

      {/* Loading */}
      {loading && <LoadingSkeleton rows={8} />}

      {/* Empty */}
      {!loading && !error && !selectedClassId && (
        <EmptyState description="请选择班级查看分析" />
      )}

      {/* Content */}
      {!loading && !error && analytics && (
        <>
          {/* Overview stats row */}
          <Row gutter={[16, 16]}>
            <Col xs={12} sm={8} md={4} xl={4}>
              <MetricCard
                title="平均分"
                value={formatScore(analytics.overview.average)}
                unit="分"
                gradient="primary"
                icon={<TrophyOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={4} xl={4}>
              <MetricCard
                title="最高分"
                value={formatScore(analytics.overview.highest)}
                unit="分"
                gradient="success"
                icon={<RiseOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={4} xl={4}>
              <MetricCard
                title="最低分"
                value={formatScore(analytics.overview.lowest)}
                unit="分"
                gradient="danger"
                icon={<FallOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={4} xl={4}>
              <MetricCard
                title="标准差"
                value={formatScore(analytics.overview.std_dev)}
                unit="分"
                gradient="warning"
                icon={<BarChartOutlined />}
              />
            </Col>
            <Col xs={12} sm={8} md={4} xl={4}>
              <MetricCard
                title="及格率"
                value={formatPercentage(analytics.overview.pass_rate)}
                unit=""
                gradient="primary"
                icon={<TeamOutlined />}
              />
            </Col>
          </Row>

          {/* Distribution chart */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <BarChartOutlined className="mr-2" />
                成绩分布
              </span>
            }
          >
            {analytics.distribution.length > 0 ? (
              <TrendChart
                data={analytics.distribution.map((d) => ({
                  range: d.range,
                  count: d.count,
                }))}
                xField="range"
                yField="count"
                yLabel="人数"
                color="#3B82F6"
                height={300}
              />
            ) : (
              <EmptyState description="暂无分布数据" />
            )}
          </Card>

          {/* Ranking table */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <TrophyOutlined className="mr-2" />
                成绩排名
              </span>
            }
          >
            <Table
              columns={rankingColumns}
              dataSource={analytics.ranking.map((r, i) => ({
                ...r,
                key: r.student_id,
              }))}
              pagination={{ pageSize: 10, showSizeChanger: true }}
              size="middle"
              locale={{ emptyText: '暂无排名数据' }}
            />
          </Card>

          {/* Two-column: Top & Bottom performers */}
          <Row gutter={[16, 16]}>
            <Col xs={24} lg={12}>
              <Card
                className="!rounded-xl shadow-sm h-full"
                title={
                  <span>
                    <TrophyOutlined className="mr-2 text-yellow-500" />
                    优秀学生
                  </span>
                }
              >
                {analytics.top_performers.length > 0 ? (
                  <List
                    dataSource={analytics.top_performers}
                    renderItem={(item) => (
                      <List.Item>
                        <List.Item.Meta
                          avatar={
                            <Avatar style={{ backgroundColor: '#22C55E' }} icon={<UserOutlined />} />
                          }
                          title={<Text strong>{item.student_name}</Text>}
                          description={
                            <Text type="success" strong>
                              平均分: {formatScore(item.average)}
                            </Text>
                          }
                        />
                      </List.Item>
                    )}
                  />
                ) : (
                  <EmptyState description="暂无优秀学生数据" />
                )}
              </Card>
            </Col>
            <Col xs={24} lg={12}>
              <Card
                className="!rounded-xl shadow-sm h-full"
                title={
                  <span>
                    <WarningOutlined className="mr-2 text-red-500" />
                    需关注学生
                  </span>
                }
              >
                {analytics.bottom_performers.length > 0 ? (
                  <List
                    dataSource={analytics.bottom_performers}
                    renderItem={(item) => (
                      <List.Item>
                        <List.Item.Meta
                          avatar={
                            <Avatar style={{ backgroundColor: '#EF4444' }} icon={<WarningOutlined />} />
                          }
                          title={<Text strong>{item.student_name}</Text>}
                          description={
                            <Text type="danger" strong>
                              平均分: {formatScore(item.average)}
                            </Text>
                          }
                        />
                      </List.Item>
                    )}
                  />
                ) : (
                  <EmptyState description="暂无需关注学生数据" />
                )}
              </Card>
            </Col>
          </Row>

          {/* Common weaknesses table */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <WarningOutlined className="mr-2" />
                常见薄弱点
              </span>
            }
          >
            <Table
              columns={weaknessColumns}
              dataSource={analytics.common_weaknesses.map((w, i) => ({
                ...w,
                key: i,
              }))}
              pagination={false}
              size="middle"
              locale={{ emptyText: '暂无薄弱点数据' }}
            />
          </Card>

          {/* Grade comparison */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <BarChartOutlined className="mr-2" />
                年级对比
              </span>
            }
          >
            {comparisonItems.length > 0 ? (
              <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-4">
                {comparisonItems.map((item, index) => {
                  const diff = item.class_value - item.grade_value;
                  const isPositive = diff >= 0;
                  return (
                    <div
                      key={index}
                      className="bg-slate-50 rounded-xl p-4 border border-slate-100"
                    >
                      <Text type="secondary" className="block text-sm mb-2">
                        {item.metric}
                      </Text>
                      <div className="flex items-baseline gap-2">
                        <Text strong className="text-xl">
                          {formatScore(item.class_value)}
                        </Text>
                        <Tag
                          color={isPositive ? 'green' : 'red'}
                          className="text-xs"
                        >
                          {isPositive ? '+' : ''}
                          {formatScore(diff)}
                        </Tag>
                      </div>
                      <Text type="secondary" className="text-xs">
                        年级平均: {formatScore(item.grade_value)}
                      </Text>
                    </div>
                  );
                })}
              </div>
            ) : (
              <EmptyState description="暂无年级对比数据" />
            )}
          </Card>
        </>
      )}
    </div>
  );
}
