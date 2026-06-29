import { useEffect, useState, useMemo } from 'react';
import { useNavigate } from 'react-router-dom';
import dayjs from 'dayjs';
import {
  Card,
  Radio,
  Select,
  DatePicker,
  Button,
  Table,
  Typography,
  message,
  Space,
  Tag,
  Row,
  Col,
} from 'antd';
import {
  DownloadOutlined,
  ArrowLeftOutlined,
  FileExcelOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import { useScoresStore } from '@/stores/scoresStore';
import { listUsers } from '@/api/users';
import { exportScores } from '@/api/scores';
import { SUBJECT_LIST, EXAM_TYPE_LABELS } from '@/utils/constants';
import { formatDate, formatScore } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';
import type { ScoreResponse, UserResponse } from '@/types/api';

const { Text } = Typography;
const { RangePicker } = DatePicker;

// ── Exam type options ─────────────────────────────────────────────
const EXAM_TYPE_OPTIONS = Object.entries(EXAM_TYPE_LABELS)
  .filter(([v]) => v !== 'other')
  .map(([value, label]) => ({ value, label }));

export default function ScoreExport() {
  const navigate = useNavigate();
  const { scores, isLoading, fetchScores, filters, setFilters } =
    useScoresStore();

  // ── Export options ─────────────────────────────────────────────
  const [exportFormat, setExportFormat] = useState<string>('xlsx');
  const [exportScope, setExportScope] = useState<string>('filtered');
  const [exportDateRange, setExportDateRange] = useState<[string, string] | null>(null);
  const [downloading, setDownloading] = useState(false);

  // ── Students for filter ────────────────────────────────────────
  const [students, setStudents] = useState<UserResponse[]>([]);

  useEffect(() => {
    listUsers({ role: 'student', page_size: 500 })
      .then((res) => setStudents(res.items))
      .catch(() => {});
  }, []);

  // ── Preview data ───────────────────────────────────────────────
  const previewData = useMemo(() => {
    return scores.slice(0, 10);
  }, [scores]);

  // ── Columns (simplified for preview) ────────────────────────────
  const previewColumns: ColumnsType<ScoreResponse> = [
    {
      title: '#',
      key: 'idx',
      width: 50,
      render: (_: unknown, __: ScoreResponse, idx: number) => (
        <Text className="text-slate-400">{idx + 1}</Text>
      ),
    },
    {
      title: '学生ID',
      dataIndex: 'student_id',
      key: 'student_id',
      width: 90,
      render: (id: number) => {
        const s = students.find((st) => st.id === id);
        return <Text className="text-slate-700">{s?.real_name ?? `#${id}`}</Text>;
      },
    },
    {
      title: '学科',
      key: 'subject',
      width: 80,
      render: (_: unknown, record: ScoreResponse) => {
        const s = SUBJECT_LIST.find((sub) => sub.id === record.subject_id);
        return <Tag color="blue">{s?.name ?? '-'}</Tag>;
      },
    },
    {
      title: '类型',
      dataIndex: 'exam_type',
      key: 'exam_type',
      width: 70,
      render: (t: string) => (
        <Text className="text-slate-500 text-xs">{EXAM_TYPE_LABELS[t] ?? t}</Text>
      ),
    },
    {
      title: '成绩',
      dataIndex: 'score_value',
      key: 'score_value',
      width: 80,
      render: (val: number) => <Text strong>{formatScore(val)}</Text>,
    },
    {
      title: '总分',
      dataIndex: 'total_score',
      key: 'total_score',
      width: 70,
      render: (val: number) => <Text className="text-slate-500">{val}</Text>,
    },
    {
      title: '日期',
      dataIndex: 'exam_date',
      key: 'exam_date',
      width: 110,
      render: (d: string) => <Text className="text-slate-500">{formatDate(d)}</Text>,
    },
    {
      title: '学期',
      dataIndex: 'term',
      key: 'term',
      width: 110,
      render: (t: string) => <Text className="text-slate-400">{t || '-'}</Text>,
    },
    {
      title: '排名',
      dataIndex: 'grade_rank',
      key: 'grade_rank',
      width: 70,
      render: (r: number | null) => (
        <Text className={r ? 'text-slate-600' : 'text-slate-300'}>{r ?? '-'}</Text>
      ),
    },
  ];

  // ── Trigger preview fetch ──────────────────────────────────────
  const handlePreview = () => {
    fetchScores();
  };

  // ── Download ───────────────────────────────────────────────────
  const handleDownload = async () => {
    setDownloading(true);
    try {
      const params: Record<string, unknown> = {
        format: exportFormat,
      };

      if (exportScope === 'filtered') {
        if (filters.studentId) params.student_id = filters.studentId;
        if (filters.subjectId) params.subject_id = filters.subjectId;
        if (filters.examType) params.exam_type = filters.examType;
        if (filters.term) params.term = filters.term;
      }

      if (exportDateRange) {
        params.start_date = exportDateRange[0];
        params.end_date = exportDateRange[1];
      }

      const blob = await exportScores(params as Parameters<typeof exportScores>[0]);

      // Create download link
      const url = window.URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      const extension = exportFormat === 'csv' ? 'csv' : 'xlsx';
      const timestamp = dayjs().format('YYYYMMDD_HHmmss');
      link.download = `成绩导出_${timestamp}.${extension}`;
      document.body.appendChild(link);
      link.click();
      document.body.removeChild(link);
      window.URL.revokeObjectURL(url);

      message.success(`导出成功: 成绩导出_${timestamp}.${extension}`);
    } catch {
      message.error('导出失败，请重试');
    } finally {
      setDownloading(false);
    }
  };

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
          <Text strong className="text-xl text-slate-800">成绩导出</Text>
          <p className="text-slate-400 text-sm mt-1">导出成绩数据为文件</p>
        </div>
      </div>

      <Row gutter={[16, 16]}>
        {/* Export options card */}
        <Col xs={24} lg={10}>
          <Card
            className="!rounded-xl border-0 shadow-sm h-full"
            title={<Text strong>导出选项</Text>}
            bodyStyle={{ padding: '16px 20px 20px' }}
          >
            <div className="space-y-6">
              {/* Format */}
              <div>
                <Text className="text-slate-500 text-sm block mb-2">导出格式</Text>
                <Radio.Group
                  value={exportFormat}
                  onChange={(e) => setExportFormat(e.target.value)}
                  optionType="button"
                  buttonStyle="solid"
                >
                  <Radio.Button value="xlsx">
                    <Space size={4}>
                      <FileExcelOutlined />
                      Excel (.xlsx)
                    </Space>
                  </Radio.Button>
                  <Radio.Button value="csv">CSV (.csv)</Radio.Button>
                </Radio.Group>
              </div>

              {/* Scope */}
              <div>
                <Text className="text-slate-500 text-sm block mb-2">导出范围</Text>
                <Radio.Group
                  value={exportScope}
                  onChange={(e) => setExportScope(e.target.value)}
                >
                  <Radio value="filtered">当前筛选结果</Radio>
                  <Radio value="all">全部成绩</Radio>
                </Radio.Group>
              </div>

              {/* Date range */}
              <div>
                <Text className="text-slate-500 text-sm block mb-2">日期范围（可选）</Text>
                <RangePicker
                  style={{ width: '100%' }}
                  placeholder={['开始日期', '结束日期']}
                  value={
                    exportDateRange
                      ? [dayjs(exportDateRange[0]), dayjs(exportDateRange[1])]
                      : undefined
                  }
                  onChange={(dates) => {
                    if (dates && dates[0] && dates[1]) {
                      setExportDateRange([
                        dates[0].format('YYYY-MM-DD'),
                        dates[1].format('YYYY-MM-DD'),
                      ]);
                    } else {
                      setExportDateRange(null);
                    }
                  }}
                />
              </div>

              {/* Filters (only shown when scope is "filtered") */}
              {exportScope === 'filtered' && (
                <div>
                  <Text className="text-slate-500 text-sm block mb-2">筛选条件</Text>
                  <div className="space-y-3">
                    {/* Subject */}
                    <Select
                      allowClear
                      placeholder="学科"
                      style={{ width: '100%' }}
                      value={filters.subjectId}
                      onChange={(val) => setFilters({ subjectId: val })}
                      options={SUBJECT_LIST.map((s) => ({ label: s.name, value: s.id }))}
                    />

                    {/* Exam type */}
                    <Select
                      allowClear
                      placeholder="考试类型"
                      style={{ width: '100%' }}
                      value={filters.examType}
                      onChange={(val) => setFilters({ examType: val })}
                      options={EXAM_TYPE_OPTIONS}
                    />

                    {/* Student */}
                    <Select
                      allowClear
                      showSearch
                      placeholder="学生（可选）"
                      style={{ width: '100%' }}
                      value={filters.studentId ?? undefined}
                      onChange={(val) => setFilters({ studentId: val })}
                      filterOption={(input, option) =>
                        (option?.label as string)
                          ?.toLowerCase()
                          .includes(input.toLowerCase())
                      }
                      options={students.map((s) => ({
                        label: `${s.real_name} (${s.student_number ?? s.username})`,
                        value: s.id,
                      }))}
                    />

                    {/* Preview trigger */}
                    <Button
                      type="dashed"
                      block
                      onClick={handlePreview}
                      loading={isLoading}
                    >
                      预览前 10 条
                    </Button>
                  </div>
                </div>
              )}
            </div>
          </Card>
        </Col>

        {/* Preview panel */}
        <Col xs={24} lg={14}>
          <Card
            className="!rounded-xl border-0 shadow-sm h-full"
            title={<Text strong>预览数据</Text>}
            bodyStyle={{ padding: 0 }}
            extra={
              <Button
                type="primary"
                size="large"
                icon={<DownloadOutlined />}
                onClick={handleDownload}
                loading={downloading}
              >
                下载导出
              </Button>
            }
          >
            {previewData.length > 0 ? (
              <>
                <Table
                  columns={previewColumns}
                  dataSource={previewData.map((item, i) => ({ ...item, _key: i }))}
                  rowKey={(r: ScoreResponse & { _key?: number }) => String(r._key ?? r.id)}
                  size="small"
                  scroll={{ x: 700 }}
                  loading={isLoading}
                  pagination={false}
                  locale={{
                    emptyText: <Text className="text-slate-400">暂无预览数据</Text>,
                  }}
                />
                <div className="p-3 text-center text-slate-400 text-sm border-t border-slate-100">
                  显示前 {previewData.length} 条 |
                  {filters.studentId || filters.subjectId || filters.examType
                    ? ' 当前筛选条件已应用'
                    : ' 未设置筛选条件'}
                </div>
              </>
            ) : (
              <div className="py-16">
                <EmptyState
                  description={'点击「预览前 10 条」查看将要导出的数据'}
                  actionLabel="预览数据"
                  onAction={handlePreview}
                />
              </div>
            )}

            {/* Download button at bottom */}
            <div className="p-4 border-t border-slate-100 flex justify-center">
              <Button
                type="primary"
                size="large"
                icon={<DownloadOutlined />}
                onClick={handleDownload}
                loading={downloading}
              >
                下载导出文件
              </Button>
            </div>
          </Card>
        </Col>
      </Row>
    </div>
  );
}
