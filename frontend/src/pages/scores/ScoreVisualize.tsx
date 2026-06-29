import { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Card,
  Select,
  Button,
  Statistic,
  Row,
  Col,
  Skeleton,
  Typography,
} from 'antd';
import {
  ReloadOutlined,
  ArrowLeftOutlined,
  BarChartOutlined,
} from '@ant-design/icons';
import dayjs from 'dayjs';
import { useAuthStore } from '@/stores/authStore';
import { listUsers } from '@/api/users';
import { getScoreStats, getScoreVisualize } from '@/api/scores';
import { SUBJECT_LIST } from '@/utils/constants';
import TrendChart from '@/components/charts/TrendChart';
import RadarChart from '@/components/charts/RadarChart';
import BoxPlot from '@/components/charts/BoxPlot';
import EmptyState from '@/components/common/EmptyState';
import type { ScoreStatsResponse, ScoreVisualizationData, UserResponse } from '@/types/api';
import type { BoxPlotDataItem } from '@/components/charts/BoxPlot';
import type { RadarIndicator, RadarDataItem } from '@/components/charts/RadarChart';

const { Text } = Typography;

export default function ScoreVisualize() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);

  // ── Filter state ───────────────────────────────────────────────
  const [students, setStudents] = useState<UserResponse[]>([]);
  const [studentId, setStudentId] = useState<number | undefined>(
    user?.role === 'student' ? user.id : undefined,
  );
  const [subjectId, setSubjectId] = useState<number | undefined>(undefined);
  const [term, setTerm] = useState<string | undefined>(undefined);

  // ── Data state ─────────────────────────────────────────────────
  const [stats, setStats] = useState<ScoreStatsResponse | null>(null);
  const [visualize, setVisualize] = useState<ScoreVisualizationData | null>(null);
  const [loading, setLoading] = useState(false);
  const [hasSearched, setHasSearched] = useState(false);

  // ── Load students ──────────────────────────────────────────────
  useEffect(() => {
    listUsers({ role: 'student', page_size: 500 })
      .then((res) => setStudents(res.items))
      .catch(() => {});
  }, []);

  // ── Load data ──────────────────────────────────────────────────
  const loadData = async () => {
    setLoading(true);
    setHasSearched(true);
    try {
      const params = {
        student_id: studentId,
        subject_id: subjectId,
        term: term,
      };

      const [statsResult, visualizeResult] = await Promise.all([
        getScoreStats(params),
        getScoreVisualize(params),
      ]);

      setStats(statsResult);
      setVisualize(visualizeResult);
    } catch {
      setStats(null);
      setVisualize(null);
    } finally {
      setLoading(false);
    }
  };

  // ── Transform data for charts ──────────────────────────────────

  // Trend chart data: group by exam_type
  const trendChartData = useMemo(() => {
    if (!visualize?.trend || visualize.trend.length === 0) return null;

    // Build a map: exam_date -> { exam_type: score_value }
    const dateMap: Record<string, Record<string, number>> = {};
    const examTypes = new Set<string>();

    visualize.trend.forEach((point) => {
      const date = dayjs(point.exam_date).format('MM-DD');
      if (!dateMap[date]) dateMap[date] = {};
      dateMap[date][point.exam_type] = point.score_value;
      examTypes.add(point.exam_type);
    });

    const sortedDates = Object.keys(dateMap).sort();
    const data = sortedDates.map((date) => ({
      date,
      ...dateMap[date],
    }));

    const yFields = Array.from(examTypes);

    return { data, yFields };
  }, [visualize]);

  // BoxPlot data: from visualize.ranking grouped by student (or subject)
  const boxPlotData = useMemo(() => {
    if (!visualize?.ranking || visualize.ranking.length === 0) return null;

    // Group scores for boxplot stats
    const groups: Record<string, number[]> = {};
    visualize.ranking.forEach((item) => {
      const key = item.student_name || `学生#${item.student_id}`;
      if (!groups[key]) groups[key] = [];
      groups[key].push(item.score_value);
    });

    return Object.entries(groups)
      .map(([name, values]) => {
        values.sort((a, b) => a - b);
        const n = values.length;
        return {
          name,
          min: values[0],
          Q1: values[Math.floor(n * 0.25)],
          median: values[Math.floor(n * 0.5)],
          Q3: values[Math.floor(n * 0.75)],
          max: values[n - 1],
        } as BoxPlotDataItem;
      })
      .slice(0, 12); // limit to 12 boxes for readability
  }, [visualize]);

  // Distribution bar chart
  const distributionChartData = useMemo(() => {
    if (!visualize?.distribution) return null;
    return Object.entries(visualize.distribution)
      .map(([range, count]) => ({ range, count }))
      .sort((a, b) => {
        const aNum = parseInt(a.range);
        const bNum = parseInt(b.range);
        return aNum - bNum;
      });
  }, [visualize]);

  // Radar chart data: multi-subject scores for selected student
  const radarData = useMemo(() => {
    if (!visualize?.ranking || visualize.ranking.length === 0) return null;

    // Group by subject (using score differences across exam types)
    const subjectScores: Record<string, number[]> = {};
    visualize.ranking.forEach((item) => {
      // When we have subject-specific data, we'd use that; for now aggregate by student
    });

    // For radar, we need to have subject breakdown. Since the API returns
    // ranking data by student, let's build a radar from student scores
    // across different subjects if we have enough data.
    const studentGroups: Record<string, number[]> = {};
    visualize.ranking.forEach((item) => {
      const key = item.student_name || `学生#${item.student_id}`;
      if (!studentGroups[key]) studentGroups[key] = [];
      studentGroups[key].push(item.score_value);
    });

    if (Object.keys(studentGroups).length < 3) return null;

    const indicators: RadarIndicator[] = Object.keys(studentGroups)
      .slice(0, 6)
      .map((name) => ({
        name,
        max: 100,
      }));

    const avgScores = Object.values(studentGroups)
      .slice(0, 6)
      .map((scores) => {
        const avg = scores.reduce((a, b) => a + b, 0) / scores.length;
        return Math.round(avg * 100) / 100;
      });

    const data: RadarDataItem[] = [
      {
        name: '成绩概览',
        value: avgScores,
      },
    ];

    return { indicators, data };
  }, [visualize]);

  // ── Compute stats display ──────────────────────────────────────
  const statsDisplay = useMemo(() => {
    if (!stats) return null;
    return {
      mean: stats.mean.toFixed(1),
      max: stats.max.toFixed(1),
      min: stats.min.toFixed(1),
      std: stats.std.toFixed(1),
    };
  }, [stats]);

  // ── Render ─────────────────────────────────────────────────────
  return (
    <div className="p-6 space-y-4 animate-fade-in">
      {/* Page header */}
      <div className="flex items-center gap-4">
        <Button
          icon={<ArrowLeftOutlined />}
          onClick={() => navigate('/scores/list')}
          type="text"
        />
        <div>
          <Text strong className="text-xl text-slate-800">成绩可视化</Text>
          <p className="text-slate-400 text-sm mt-1">通过图表直观分析学生成绩数据</p>
        </div>
      </div>

      {/* Filters */}
      <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: '16px 20px' }}>
        <div className="flex flex-wrap items-center gap-3">
          {/* Student selector */}
          <Select
            allowClear
            showSearch
            placeholder="选择学生"
            style={{ width: 200 }}
            value={studentId}
            onChange={(val) => setStudentId(val)}
            filterOption={(input, option) =>
              (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
            }
            options={students.map((s) => ({
              label: `${s.real_name} (${s.student_number ?? s.username})`,
              value: s.id,
            }))}
          />

          {/* Subject selector */}
          <Select
            allowClear
            placeholder="选择学科"
            style={{ width: 140 }}
            value={subjectId}
            onChange={(val) => setSubjectId(val)}
            options={SUBJECT_LIST.map((s) => ({ label: s.name, value: s.id }))}
          />

          {/* Term input */}
          <Select
            allowClear
            placeholder="选择学期"
            style={{ width: 180 }}
            value={term}
            onChange={(val) => setTerm(val)}
            options={[
              { label: '2024-2025-1', value: '2024-2025-1' },
              { label: '2024-2025-2', value: '2024-2025-2' },
              { label: '2025-2026-1', value: '2025-2026-1' },
              { label: '2025-2026-2', value: '2025-2026-2' },
            ]}
          />

          <Button
            type="primary"
            icon={<ReloadOutlined />}
            onClick={loadData}
            loading={loading}
          >
            刷新
          </Button>
        </div>
      </Card>

      {/* Content */}
      {!hasSearched ? (
        <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 64 }}>
          <EmptyState
            description="选择筛选条件查看可视化"
            actionLabel="开始分析"
            onAction={loadData}
          />
        </Card>
      ) : loading ? (
        <div className="space-y-4">
          {/* Stats skeleton */}
          <Row gutter={[16, 16]}>
            {[1, 2, 3, 4].map((i) => (
              <Col xs={12} sm={6} key={i}>
                <Card className="!rounded-xl border-0 shadow-sm">
                  <Skeleton active paragraph={{ rows: 1 }} title={{ width: '60%' }} />
                </Card>
              </Col>
            ))}
          </Row>
          {/* Charts skeleton */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {[1, 2, 3, 4].map((i) => (
              <Card key={i} className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 24 }}>
                <Skeleton active paragraph={{ rows: 6 }} title={{ width: '40%' }} />
              </Card>
            ))}
          </div>
        </div>
      ) : (
        <div className="space-y-4">
          {/* Stats row */}
          {statsDisplay && (
            <Row gutter={[16, 16]}>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: '16px 20px' }}>
                  <Statistic
                    title={<Text className="text-slate-500 text-sm">平均分</Text>}
                    value={statsDisplay.mean}
                    suffix="分"
                    valueStyle={{ color: '#3B82F6', fontWeight: 700, fontSize: 28 }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: '16px 20px' }}>
                  <Statistic
                    title={<Text className="text-slate-500 text-sm">最高分</Text>}
                    value={statsDisplay.max}
                    suffix="分"
                    valueStyle={{ color: '#22C55E', fontWeight: 700, fontSize: 28 }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: '16px 20px' }}>
                  <Statistic
                    title={<Text className="text-slate-500 text-sm">最低分</Text>}
                    value={statsDisplay.min}
                    suffix="分"
                    valueStyle={{ color: '#EF4444', fontWeight: 700, fontSize: 28 }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: '16px 20px' }}>
                  <Statistic
                    title={<Text className="text-slate-500 text-sm">标准差</Text>}
                    value={statsDisplay.std}
                    valueStyle={{ color: '#8B5CF6', fontWeight: 700, fontSize: 28 }}
                  />
                </Card>
              </Col>
            </Row>
          )}

          {/* 2x2 Chart grid */}
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Chart 1: Trend Chart */}
            <Card
              className="!rounded-xl border-0 shadow-sm"
              bodyStyle={{ padding: '16px 20px 8px' }}
            >
              {trendChartData ? (
                <TrendChart
                  data={trendChartData.data}
                  xField="date"
                  yField={trendChartData.yFields}
                  title="成绩趋势"
                  smooth
                  areaFill
                  yLabel="分数"
                  xLabel="日期"
                />
              ) : (
                <EmptyState description="暂无趋势数据" />
              )}
            </Card>

            {/* Chart 2: Box Plot */}
            <Card
              className="!rounded-xl border-0 shadow-sm"
              bodyStyle={{ padding: '16px 20px 8px' }}
            >
              {boxPlotData ? (
                <BoxPlot
                  data={boxPlotData}
                  title="班级对比"
                  yLabel="分数"
                  height={400}
                />
              ) : (
                <EmptyState description="暂无排名数据" />
              )}
            </Card>

            {/* Chart 3: Distribution Bar Chart */}
            <Card
              className="!rounded-xl border-0 shadow-sm"
              bodyStyle={{ padding: '16px 20px 8px' }}
            >
              {distributionChartData ? (
                <TrendChart
                  data={distributionChartData}
                  xField="range"
                  yField="count"
                  title="分数分布"
                  yLabel="人数"
                  xLabel="分数段"
                  color="#22C55E"
                />
              ) : (
                <EmptyState description="暂无分布数据" />
              )}
            </Card>

            {/* Chart 4: Radar Chart */}
            <Card
              className="!rounded-xl border-0 shadow-sm"
              bodyStyle={{ padding: '16px 20px 8px' }}
            >
              {radarData ? (
                <RadarChart
                  data={radarData.data}
                  indicators={radarData.indicators}
                  title="学科雷达"
                  height={380}
                />
              ) : (
                <div className="flex flex-col items-center justify-center py-12">
                  <BarChartOutlined className="text-4xl text-slate-300 mb-3" />
                  <Text className="text-slate-400">
                    {studentId ? '多学科数据不足，无法生成雷达图' : '请选择学生以查看学科雷达'}
                  </Text>
                </div>
              )}
            </Card>
          </div>

          {/* No data at all */}
          {!stats && !visualize && (
            <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 64 }}>
              <EmptyState description="暂无成绩数据，请调整筛选条件" />
            </Card>
          )}
        </div>
      )}
    </div>
  );
}
