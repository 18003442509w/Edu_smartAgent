import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Select,
  InputNumber,
  Table,
  Card,
  Row,
  Col,
  Statistic,
  Progress,
  Button,
  Alert,
  Typography,
} from 'antd';
import {
  SearchOutlined,
  TrophyOutlined,
  TeamOutlined,
  BarChartOutlined,
  RiseOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';

import { getGradeOverview } from '@/api/analytics';
import type { GradeOverview } from '@/types/education';
import TrendChart from '@/components/charts/TrendChart';
import BoxPlot, { type BoxPlotDataItem } from '@/components/charts/BoxPlot';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import { formatScore, formatPercentage } from '@/utils/format';

const { Text, Title } = Typography;

// ── Class table record ───────────────────────────────────────────
interface ClassRecord {
  key: number;
  class_id: number;
  class_name: string;
  average: number;
  pass_rate: number;
  student_count: number;
}

// ── Academic year options ────────────────────────────────────────
const generateAcademicYears = (): string[] => {
  const currentYear = new Date().getFullYear();
  const years: string[] = [];
  for (let i = 0; i < 5; i++) {
    const start = currentYear - i;
    years.push(`${start}-${start + 1}`);
  }
  return years;
};

// ── Component ────────────────────────────────────────────────────
export default function GradeOverviewPage() {
  // ── State ──────────────────────────────────────────────────────
  const [grade, setGrade] = useState<number | null>(null);
  const [academicYear, setAcademicYear] = useState<string>(
    generateAcademicYears()[0],
  );
  const [overview, setOverview] = useState<GradeOverview | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // ── Fetch data ─────────────────────────────────────────────────
  const fetchData = useCallback(async () => {
    if (grade === null || grade === undefined) return;
    setLoading(true);
    setError(null);
    try {
      const data = await getGradeOverview(grade, academicYear);
      setOverview(data);
    } catch {
      setError('获取年级概览数据失败');
      setOverview(null);
    } finally {
      setLoading(false);
    }
  }, [grade, academicYear]);

  useEffect(() => {
    fetchData();
  }, [fetchData]);

  // ── Handlers ────────────────────────────────────────────────────
  const handleGradeChange = useCallback((value: number | null) => {
    setGrade(value);
  }, []);

  const handleAcademicYearChange = useCallback((value: string) => {
    setAcademicYear(value);
  }, []);

  // ── Academic year options ──────────────────────────────────────
  const academicYearOptions = useMemo(
    () =>
      generateAcademicYears().map((y) => ({
        value: y,
        label: `${y}学年`,
      })),
    [],
  );

  // ── Class table columns ────────────────────────────────────────
  const classColumns = useMemo<ColumnsType<ClassRecord>>(
    () => [
      {
        title: '班级',
        dataIndex: 'class_name',
        key: 'class_name',
        render: (name: string) => <Text strong>{name}</Text>,
      },
      {
        title: '平均分',
        dataIndex: 'average',
        key: 'average',
        align: 'center',
        sorter: (a, b) => a.average - b.average,
        defaultSortOrder: 'descend',
        render: (avg: number) => (
          <Text
            strong
            style={{
              color: avg >= 85 ? '#22C55E' : avg >= 60 ? '#3B82F6' : '#EF4444',
            }}
          >
            {formatScore(avg)}
          </Text>
        ),
      },
      {
        title: '及格率',
        dataIndex: 'pass_rate',
        key: 'pass_rate',
        align: 'center',
        width: 180,
        sorter: (a, b) => a.pass_rate - b.pass_rate,
        render: (rate: number) => (
          <Progress
            percent={Math.round(rate * 100)}
            size="small"
            strokeColor={
              rate >= 0.9 ? '#22C55E' : rate >= 0.6 ? '#F59E0B' : '#EF4444'
            }
          />
        ),
      },
      {
        title: '学生数',
        dataIndex: 'student_count',
        key: 'student_count',
        align: 'center',
        width: 100,
        render: (count: number) => <Text>{count}</Text>,
      },
      {
        title: '操作',
        key: 'actions',
        align: 'center',
        width: 120,
        render: (_: unknown, record: ClassRecord) => (
          <Button
            type="link"
            size="small"
            icon={<SearchOutlined />}
            disabled
          >
            查看详情
          </Button>
        ),
      },
    ],
    [],
  );

  // ── Box plot data ──────────────────────────────────────────────
  const boxPlotData = useMemo(() => {
    if (!overview?.subject_boxplot) return [];
    return overview.subject_boxplot.map((bp) => ({
      name: bp.subject,
      min: bp.min,
      Q1: bp.q1,
      median: bp.median,
      Q3: bp.q3,
      max: bp.max,
      outliers: bp.outliers || [],
    }));
  }, [overview]);

  // ── Summary stats ──────────────────────────────────────────────
  const summaryStats = useMemo(() => {
    if (!overview?.classes || overview.classes.length === 0) {
      return {
        totalClasses: 0,
        totalStudents: 0,
        overallAverage: 0,
        overallPassRate: 0,
      };
    }
    const totalStudents = overview.classes.reduce(
      (sum, c) => sum + c.student_count,
      0,
    );
    const overallAverage =
      overview.classes.reduce((sum, c) => sum + c.average * c.student_count, 0) /
      (totalStudents || 1);
    const overallPassRate =
      overview.classes.reduce((sum, c) => sum + c.pass_rate * c.student_count, 0) /
      (totalStudents || 1);
    return {
      totalClasses: overview.classes.length,
      totalStudents,
      overallAverage,
      overallPassRate,
    };
  }, [overview]);

  // ── Render ──────────────────────────────────────────────────────
  const hasSelection = grade !== null && grade !== undefined;

  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Title level={3} className="!mb-1">
            年级概览
          </Title>
          <Text type="secondary">查看全年级各班级的综合数据对比</Text>
        </div>
        <div className="flex gap-3">
          <div className="flex items-center gap-2">
            <Text type="secondary" className="whitespace-nowrap text-sm">
              年级:
            </Text>
            <InputNumber
              min={1}
              max={12}
              placeholder="年级"
              value={grade}
              onChange={handleGradeChange}
              style={{ width: 100 }}
              size="large"
            />
          </div>
          <Select
            value={academicYear}
            onChange={handleAcademicYearChange}
            options={academicYearOptions}
            style={{ width: 160 }}
            size="large"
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
      {!loading && !error && !hasSelection && (
        <EmptyState description="请选择年级和学年" />
      )}

      {/* Content */}
      {!loading && !error && overview && (
        <>
          {/* Summary stats row */}
          <Row gutter={[16, 16]}>
            <Col xs={12} sm={6}>
              <Card className="!rounded-xl shadow-sm text-center">
                <Statistic
                  title="班级总数"
                  value={summaryStats.totalClasses}
                  prefix={<TeamOutlined />}
                  valueStyle={{ color: '#3B82F6' }}
                />
              </Card>
            </Col>
            <Col xs={12} sm={6}>
              <Card className="!rounded-xl shadow-sm text-center">
                <Statistic
                  title="学生总数"
                  value={summaryStats.totalStudents}
                  prefix={<TeamOutlined />}
                  valueStyle={{ color: '#22C55E' }}
                />
              </Card>
            </Col>
            <Col xs={12} sm={6}>
              <Card className="!rounded-xl shadow-sm text-center">
                <Statistic
                  title="年级平均分"
                  value={formatScore(summaryStats.overallAverage)}
                  prefix={<TrophyOutlined />}
                  valueStyle={{ color: '#8B5CF6' }}
                />
              </Card>
            </Col>
            <Col xs={12} sm={6}>
              <Card className="!rounded-xl shadow-sm text-center">
                <Statistic
                  title="年级及格率"
                  value={formatPercentage(summaryStats.overallPassRate)}
                  prefix={<RiseOutlined />}
                  valueStyle={{ color: '#F59E0B' }}
                />
              </Card>
            </Col>
          </Row>

          {/* Class comparison table */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <BarChartOutlined className="mr-2" />
                班级对比
              </span>
            }
          >
            <Table
              columns={classColumns}
              dataSource={overview.classes.map((c) => ({
                key: c.class_id,
                ...c,
              }))}
              pagination={false}
              size="middle"
              locale={{ emptyText: '暂无班级数据' }}
            />
          </Card>

          {/* Subject boxplots */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <BarChartOutlined className="mr-2" />
                学科成绩分布箱线图
              </span>
            }
          >
            {boxPlotData.length > 0 ? (
              <Row gutter={[16, 16]}>
                {boxPlotData.map((bp) => (
                  <Col xs={24} md={12} lg={8} key={bp.name}>
                    <BoxPlot
                      data={[bp]}
                      title={bp.name}
                      height={320}
                      yLabel="分数"
                    />
                  </Col>
                ))}
              </Row>
            ) : (
              <EmptyState description="暂无箱线图数据" />
            )}
          </Card>

          {/* Year-over-year trend */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <RiseOutlined className="mr-2" />
                历年趋势对比
              </span>
            }
          >
            {overview.year_over_year_trend.length > 0 ? (
              <TrendChart
                data={overview.year_over_year_trend}
                xField="year"
                yField={['average', 'pass_rate']}
                yLabel="数值"
                smooth
                height={360}
                color={['#3B82F6', '#22C55E']}
              />
            ) : (
              <EmptyState description="暂无历年趋势数据" />
            )}
          </Card>

          {/* Curriculum alignment */}
          <Card
            className="!rounded-xl shadow-sm"
            title={
              <span>
                <TrophyOutlined className="mr-2" />
                课程匹配度
              </span>
            }
          >
            {overview.curriculum_alignment.length > 0 ? (
              <div className="space-y-4">
                {overview.curriculum_alignment.map((item, index) => (
                  <div key={index} className="flex items-center gap-4">
                    <Text strong className="w-24 text-right">
                      {item.subject}
                    </Text>
                    <div className="flex-1">
                      <Progress
                        percent={Math.round(item.alignment_score * 100)}
                        size="small"
                        strokeColor={
                          item.alignment_score >= 0.8
                            ? '#22C55E'
                            : item.alignment_score >= 0.6
                              ? '#F59E0B'
                              : '#EF4444'
                        }
                      />
                    </div>
                    <Text type="secondary" className="w-16">
                      {formatPercentage(item.alignment_score)}
                    </Text>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState description="暂无课程匹配度数据" />
            )}
          </Card>
        </>
      )}
    </div>
  );
}
