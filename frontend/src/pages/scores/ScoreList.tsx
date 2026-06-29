import { useEffect, useMemo, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import dayjs from 'dayjs';
import {
  Table,
  Button,
  Select,
  DatePicker,
  InputNumber,
  Popconfirm,
  Space,
  Tag,
  Card,
  Alert,
  message,
  Typography,
} from 'antd';
import {
  SearchOutlined,
  EditOutlined,
  DeleteOutlined,
  ExportOutlined,
  PlusOutlined,
  CloseOutlined,
  CheckOutlined,
} from '@ant-design/icons';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import type { SorterResult } from 'antd/es/table/interface';
import { useScoresStore } from '@/stores/scoresStore';
import { useAuthStore } from '@/stores/authStore';
import { listUsers, getClasses, getClassStudents } from '@/api/users';
import { SUBJECT_LIST, EXAM_TYPE_LABELS, PAGE_SIZE_OPTIONS } from '@/utils/constants';
import { formatDate, formatScore } from '@/utils/format';
import { validateScore } from '@/utils/validation';
import type { ScoreResponse, ScoreUpdate, UserResponse, ClassResponse } from '@/types/api';

const { Text } = Typography;
const { RangePicker } = DatePicker;

// ── Exam type options for selects ─────────────────────────────────
const EXAM_TYPE_OPTIONS = Object.entries(EXAM_TYPE_LABELS)
  .filter(([v]) => v !== 'other')
  .map(([value, label]) => ({ value, label }));

export default function ScoreList() {
  const navigate = useNavigate();
  const user = useAuthStore((s) => s.user);
  // For student role: default filter to own data
  const defaultStudentId = user?.role === 'student' ? user.id : undefined;
  const {
    scores,
    totalScores,
    page,
    pageSize,
    filters,
    selectedRows,
    isLoading,
    error,
    fetchScores,
    updateScore,
    deleteScore,
    setFilters,
    setPage,
    setPageSize,
    setSelectedRows,
    clearError,
  } = useScoresStore();

  // ── Student / Class data for lookup ────────────────────────────
  const [students, setStudents] = useState<UserResponse[]>([]);
  const [classes, setClasses] = useState<ClassResponse[]>([]);
  const [selectedClassId, setSelectedClassId] = useState<number | undefined>(undefined);
  const [studentsLoading, setStudentsLoading] = useState(false);

  // Map student_id -> user object
  const studentMap = useMemo(() => {
    const map: Record<number, UserResponse> = {};
    students.forEach((s) => {
      map[s.id] = s;
    });
    return map;
  }, [students]);

  // Fetch classes and students on mount
  useEffect(() => {
    const loadData = async () => {
      setStudentsLoading(true);
      try {
        const classList = await getClasses({});
        setClasses(classList);
        const studentResults = await listUsers({ role: 'student', page_size: 500 });
        setStudents(studentResults.items);
      } catch {
        // Non-critical, just won't show names
      } finally {
        setStudentsLoading(false);
      }
    };
    loadData();
  }, []);

  // When class changes, load class students
  useEffect(() => {
    if (!selectedClassId) return;
    const loadClassStudents = async () => {
      try {
        const classStudents = await getClassStudents(selectedClassId);
        setStudents(classStudents);
      } catch {
        // fallback to all students
      }
    };
    loadClassStudents();
  }, [selectedClassId]);

  // Initial fetch with default student filter for student role
  useEffect(() => {
    if (defaultStudentId) {
      setFilters({ studentId: defaultStudentId });
    }
    fetchScores();
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Inline edit state ──────────────────────────────────────────
  const [editingKey, setEditingKey] = useState<number | null>(null);
  const [editingValues, setEditingValues] = useState<{
    score_value: number;
    exam_type: string;
  }>({ score_value: 0, exam_type: 'quiz' });

  const isEditing = (record: ScoreResponse) => record.id === editingKey;

  const startEdit = (record: ScoreResponse) => {
    setEditingKey(record.id);
    setEditingValues({
      score_value: record.score_value,
      exam_type: record.exam_type,
    });
  };

  const cancelEdit = () => {
    setEditingKey(null);
  };

  const saveEdit = async (record: ScoreResponse) => {
    const validation = validateScore(editingValues.score_value, record.total_score);
    if (!validation.valid) {
      message.error(validation.message);
      return;
    }
    const data: ScoreUpdate = {
      score_value: editingValues.score_value,
      exam_type: editingValues.exam_type,
    };
    const ok = await updateScore(record.id, data);
    if (ok) {
      message.success('成绩更新成功');
      setEditingKey(null);
    } else {
      message.error('更新失败');
    }
  };

  // ── Search ─────────────────────────────────────────────────────
  const handleSearch = () => {
    fetchScores();
  };

  // ── Batch actions ──────────────────────────────────────────────
  const handleBatchDelete = async () => {
    let successCount = 0;
    let failCount = 0;
    for (const id of selectedRows) {
      try {
        await deleteScore(id);
        successCount++;
      } catch {
        failCount++;
      }
    }
    if (failCount === 0) {
      message.success(`成功删除 ${successCount} 条记录`);
    } else {
      message.warning(`删除 ${successCount} 条，失败 ${failCount} 条`);
    }
    setSelectedRows([]);
    fetchScores();
  };

  const handleExportSelected = () => {
    navigate(`/scores/export?ids=${selectedRows.join(',')}`);
  };

  // ── Table change (sort + pagination) ──────────────────────────
  const handleTableChange = (
    pagination: TablePaginationConfig,
    _filters: unknown,
    sorter: SorterResult<ScoreResponse> | SorterResult<ScoreResponse>[],
  ) => {
    if (pagination.current && pagination.current !== page) {
      setPage(pagination.current);
    }
    if (pagination.pageSize && pagination.pageSize !== pageSize) {
      setPageSize(pagination.pageSize);
    }
    const s = Array.isArray(sorter) ? sorter[0] : sorter;
    if (s.field) {
      setFilters({
        sortBy: s.field as string,
        sortOrder: s.order === 'ascend' ? 'asc' : s.order === 'descend' ? 'desc' : undefined,
      });
    }
  };

  // Refetch when sort/pagination change filters
  useEffect(() => {
    if (filters.sortBy || filters.sortOrder) {
      fetchScores();
    }
  }, [filters.sortBy, filters.sortOrder, page, pageSize]); // eslint-disable-line react-hooks/exhaustive-deps

  // ── Row selection ──────────────────────────────────────────────
  const rowSelection = {
    selectedRowKeys: selectedRows,
    onChange: (keys: React.Key[]) => {
      setSelectedRows(keys as number[]);
    },
  };

  // ── Columns ────────────────────────────────────────────────────
  const columns: ColumnsType<ScoreResponse> = [
    {
      title: '姓名',
      key: 'student_name',
      width: 100,
      render: (_: unknown, record: ScoreResponse) => {
        const student = studentMap[record.student_id];
        return (
          <Text className={student ? 'text-slate-800' : 'text-slate-400'}>
            {student?.real_name ?? `学生#${record.student_id}`}
          </Text>
        );
      },
    },
    {
      title: '学号',
      key: 'student_number',
      width: 120,
      render: (_: unknown, record: ScoreResponse) => {
        const student = studentMap[record.student_id];
        return <Text className="text-slate-500">{student?.student_number ?? '-'}</Text>;
      },
    },
    {
      title: '学科',
      key: 'subject_id',
      width: 100,
      render: (_: unknown, record: ScoreResponse) => {
        const subject = SUBJECT_LIST.find((s) => s.id === record.subject_id);
        return <Tag color="blue">{subject?.name ?? `学科#${record.subject_id}`}</Tag>;
      },
    },
    {
      title: '考试成绩',
      dataIndex: 'score_value',
      key: 'score_value',
      width: 110,
      sorter: true,
      render: (_: unknown, record: ScoreResponse) => {
        if (isEditing(record)) {
          return (
            <InputNumber
              min={0}
              max={record.total_score}
              value={editingValues.score_value}
              onChange={(val) =>
                setEditingValues((prev) => ({ ...prev, score_value: val ?? 0 }))
              }
              style={{ width: 80 }}
              size="small"
            />
          );
        }
        const pct = record.total_score > 0 ? record.score_value / record.total_score : 0;
        const colorClass =
          pct >= 0.9 ? 'text-emerald-600' : pct >= 0.6 ? 'text-blue-600' : 'text-red-500';
        return <Text strong className={colorClass}>{formatScore(record.score_value)}</Text>;
      },
    },
    {
      title: '总分',
      dataIndex: 'total_score',
      key: 'total_score',
      width: 80,
      sorter: true,
      render: (val: number) => <Text className="text-slate-500">{val}</Text>,
    },
    {
      title: '考试类型',
      dataIndex: 'exam_type',
      key: 'exam_type',
      width: 90,
      render: (examType: string, record: ScoreResponse) => {
        if (isEditing(record)) {
          return (
            <Select
              value={editingValues.exam_type}
              onChange={(val) =>
                setEditingValues((prev) => ({ ...prev, exam_type: val }))
              }
              options={EXAM_TYPE_OPTIONS}
              style={{ width: 90 }}
              size="small"
            />
          );
        }
        const colors: Record<string, string> = {
          quiz: 'purple',
          midterm: 'orange',
          final: 'red',
          practice: 'green',
        };
        return (
          <Tag color={colors[examType] ?? 'default'}>
            {EXAM_TYPE_LABELS[examType] ?? examType}
          </Tag>
        );
      },
    },
    {
      title: '考试日期',
      dataIndex: 'exam_date',
      key: 'exam_date',
      width: 120,
      sorter: true,
      render: (date: string) => <Text className="text-slate-600">{formatDate(date)}</Text>,
    },
    {
      title: '学期',
      dataIndex: 'term',
      key: 'term',
      width: 120,
      render: (term: string) => <Text className="text-slate-500">{term || '-'}</Text>,
    },
    {
      title: '排名',
      dataIndex: 'grade_rank',
      key: 'grade_rank',
      width: 80,
      sorter: true,
      render: (rank: number | null) => {
        if (rank === null || rank === undefined)
          return <Text className="text-slate-300">-</Text>;
        const colorClass =
          rank <= 3 ? 'text-orange-500' : rank <= 10 ? 'text-blue-500' : 'text-slate-600';
        return <Text strong className={colorClass}>{rank}</Text>;
      },
    },
    {
      title: '操作',
      key: 'actions',
      width: 140,
      fixed: 'right',
      render: (_: unknown, record: ScoreResponse) => {
        if (isEditing(record)) {
          return (
            <Space size="small">
              <Button
                type="link"
                size="small"
                icon={<CheckOutlined />}
                onClick={() => saveEdit(record)}
              >
                保存
              </Button>
              <Button
                type="link"
                size="small"
                icon={<CloseOutlined />}
                onClick={cancelEdit}
                danger
              >
                取消
              </Button>
            </Space>
          );
        }
        return (
          <Space size="small">
            <Button
              type="link"
              size="small"
              icon={<EditOutlined />}
              onClick={() => startEdit(record)}
              disabled={editingKey !== null}
            >
              编辑
            </Button>
            <Popconfirm
              title="确认删除"
              description="确定要删除这条成绩记录吗？"
              onConfirm={async () => {
                await deleteScore(record.id);
                message.success('删除成功');
              }}
              okText="确定"
              cancelText="取消"
            >
              <Button type="link" size="small" danger icon={<DeleteOutlined />}>
                删除
              </Button>
            </Popconfirm>
          </Space>
        );
      },
    },
  ];

  // ── Render ─────────────────────────────────────────────────────
  return (
    <div className="p-6 space-y-4 animate-fade-in">
      {/* Page header */}
      <div className="flex items-center justify-between">
        <div>
          <Text strong className="text-xl text-slate-800">成绩管理</Text>
          <p className="text-slate-400 text-sm mt-1">查看和管理所有学生成绩记录</p>
        </div>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          onClick={() => navigate('/scores/input')}
        >
          录入成绩
        </Button>
      </div>

      {/* Error alert */}
      {error && (
        <Alert
          message={error}
          type="error"
          closable
          onClose={clearError}
          className="!rounded-xl"
        />
      )}

      {/* Filters bar */}
      <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: '16px 20px' }}>
        <div className="flex flex-wrap items-center gap-3">
          {/* Class selector */}
          <Select
            allowClear
            placeholder="选择班级"
            style={{ width: 140 }}
            value={selectedClassId}
            onChange={(val) => {
              setSelectedClassId(val);
              if (!val) {
                // Reload all students when class is cleared
                listUsers({ role: 'student', page_size: 500 }).then((r) =>
                  setStudents(r.items),
                );
              }
            }}
            options={classes.map((c) => ({ label: c.name, value: c.id }))}
            loading={studentsLoading}
          />

          {/* Student selector */}
          <Select
            allowClear
            showSearch
            placeholder="选择学生"
            style={{ width: 180 }}
            value={filters.studentId ?? undefined}
            onChange={(val) => setFilters({ studentId: val })}
            filterOption={(input, option) =>
              (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
            }
            options={students.map((s) => ({
              label: `${s.real_name} (${s.student_number ?? s.username})`,
              value: s.id,
            }))}
            loading={studentsLoading}
          />

          {/* Subject selector */}
          <Select
            allowClear
            placeholder="学科"
            style={{ width: 110 }}
            value={filters.subjectId}
            onChange={(val) => setFilters({ subjectId: val })}
            options={SUBJECT_LIST.map((s) => ({ label: s.name, value: s.id }))}
          />

          {/* Exam type selector */}
          <Select
            allowClear
            placeholder="考试类型"
            style={{ width: 110 }}
            value={filters.examType}
            onChange={(val) => setFilters({ examType: val })}
            options={EXAM_TYPE_OPTIONS}
          />

          {/* Date range */}
          <RangePicker
            placeholder={['开始日期', '结束日期']}
            value={
              filters.startDate && filters.endDate
                ? [dayjs(filters.startDate), dayjs(filters.endDate)]
                : undefined
            }
            onChange={(dates) => {
              if (dates && dates[0] && dates[1]) {
                setFilters({
                  startDate: dates[0].format('YYYY-MM-DD'),
                  endDate: dates[1].format('YYYY-MM-DD'),
                });
              } else {
                setFilters({ startDate: undefined, endDate: undefined });
              }
            }}
          />

          {/* Search button */}
          <Button type="primary" icon={<SearchOutlined />} onClick={handleSearch}>
            搜索
          </Button>
        </div>
      </Card>

      {/* Batch action toolbar */}
      {selectedRows.length > 0 && (
        <Card
          className="!rounded-xl border-0 shadow-sm bg-blue-50"
          bodyStyle={{ padding: '12px 20px' }}
        >
          <div className="flex items-center justify-between">
            <Text className="text-blue-700 font-medium">
              {selectedRows.length}项已选择
            </Text>
            <Space>
              <Button icon={<ExportOutlined />} onClick={handleExportSelected}>
                导出选中
              </Button>
              <Popconfirm
                title="批量删除"
                description={`确定要删除选中的 ${selectedRows.length} 条记录吗？`}
                onConfirm={handleBatchDelete}
                okText="确定"
                cancelText="取消"
              >
                <Button danger icon={<DeleteOutlined />}>
                  批量删除
                </Button>
              </Popconfirm>
              <Button icon={<CloseOutlined />} onClick={() => setSelectedRows([])}>
                取消选择
              </Button>
            </Space>
          </div>
        </Card>
      )}

      {/* Scores table */}
      <Card className="!rounded-xl border-0 shadow-sm" bodyStyle={{ padding: 0 }}>
        <Table
          rowKey="id"
          columns={columns}
          dataSource={scores}
          loading={isLoading}
          rowSelection={rowSelection}
          onChange={handleTableChange}
          scroll={{ x: 1100 }}
          size="middle"
          locale={{
            emptyText: (
              <div className="py-12">
                <Text className="text-slate-400">暂无成绩数据</Text>
              </div>
            ),
          }}
          pagination={{
            current: page,
            pageSize: pageSize,
            total: totalScores,
            showSizeChanger: true,
            showQuickJumper: true,
            pageSizeOptions: PAGE_SIZE_OPTIONS,
            showTotal: (total) => `共 ${total} 条记录`,
          }}
          className="score-table"
          onRow={(record) => ({
            className: editingKey === record.id ? 'bg-blue-50' : 'hover:bg-slate-50',
          })}
        />
      </Card>
    </div>
  );
}
