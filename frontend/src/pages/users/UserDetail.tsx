import { useState, useEffect, useCallback } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Card, Descriptions, Avatar, Tabs, Table, Button, Tag, Space,
  message, Modal, Form, Input, Select, Spin, Typography,
} from 'antd';
import {
  UserOutlined, EditOutlined, ArrowLeftOutlined,
  BookOutlined, BarChartOutlined, FileTextOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import { listUsers, updateUser } from '@/api/users';
import { listScores } from '@/api/scores';
import type { UserResponse, UserUpdate, ScoreResponse, PaginatedResponse } from '@/types/api';
import { ROLE_LABELS, ROLE_COLORS, SUBJECT_LIST } from '@/utils/constants';
import { formatDate, formatScore } from '@/utils/format';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';

const { Title, Text } = Typography;

interface EditFormValues {
  real_name: string;
  role: 'admin' | 'teacher' | 'student' | 'parent';
  student_number?: string;
  avatar_url?: string;
}

export default function UserDetail() {
  const { userId } = useParams<{ userId: string }>();
  const navigate = useNavigate();
  const [user, setUser] = useState<UserResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [editVisible, setEditVisible] = useState(false);
  const [editLoading, setEditLoading] = useState(false);
  const [form] = Form.useForm<EditFormValues>();

  // Scores
  const [scores, setScores] = useState<ScoreResponse[]>([]);
  const [scoresTotal, setScoresTotal] = useState(0);
  const [scoresLoading, setScoresLoading] = useState(false);
  const [scoresPage, setScoresPage] = useState(1);
  const [scoresPageSize, setScoresPageSize] = useState(10);

  // Analytics summary
  const [analyticsSummary, setAnalyticsSummary] = useState<{
    totalExams: number;
    averageScore: string;
    highestScore: string;
    lowestScore: string;
  } | null>(null);

  const fetchUser = useCallback(async () => {
    if (!userId) return;
    setLoading(true);
    setError(null);
    try {
      const res: PaginatedResponse<UserResponse> = await listUsers({ id: Number(userId), page: 1, page_size: 1 });
      if (res.items.length === 0) {
        setError('用户不存在');
        setUser(null);
      } else {
        setUser(res.items[0]);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '获取用户信息失败';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, [userId]);

  const fetchScores = useCallback(async () => {
    if (!userId || !user || user.role !== 'student') return;
    setScoresLoading(true);
    try {
      const res: PaginatedResponse<ScoreResponse> = await listScores({
        student_id: Number(userId),
        page: scoresPage,
        page_size: scoresPageSize,
      });
      setScores(res.items);
      setScoresTotal(res.total);
    } catch {
      // Silently handle score fetch errors
    } finally {
      setScoresLoading(false);
    }
  }, [userId, user, scoresPage, scoresPageSize]);

  const fetchAnalyticsSummary = useCallback(async () => {
    if (!userId || !user || user.role !== 'student') return;
    try {
      const res: PaginatedResponse<ScoreResponse> = await listScores({
        student_id: Number(userId),
        page: 1,
        page_size: 1000,
      });
      const items = res.items;
      if (items.length > 0) {
        const numericScores = items
          .map((s) => (s.score_value / s.total_score) * 100)
          .filter((n) => !isNaN(n));
        setAnalyticsSummary({
          totalExams: items.length,
          averageScore: numericScores.length > 0
            ? (numericScores.reduce((a, b) => a + b, 0) / numericScores.length).toFixed(1) + '%'
            : 'N/A',
          highestScore: numericScores.length > 0
            ? Math.max(...numericScores).toFixed(1) + '%'
            : 'N/A',
          lowestScore: numericScores.length > 0
            ? Math.min(...numericScores).toFixed(1) + '%'
            : 'N/A',
        });
      }
    } catch {
      // Silently handle
    }
  }, [userId, user]);

  useEffect(() => {
    fetchUser();
  }, [fetchUser]);

  useEffect(() => {
    if (user) {
      fetchScores();
    }
  }, [user, fetchScores]);

  useEffect(() => {
    if (user) {
      fetchAnalyticsSummary();
    }
  }, [user, fetchAnalyticsSummary]);

  const openEditModal = () => {
    if (!user) return;
    form.setFieldsValue({
      real_name: user.real_name,
      role: user.role,
      student_number: user.student_number || undefined,
      avatar_url: user.avatar_url || undefined,
    });
    setEditVisible(true);
  };

  const handleEditSubmit = async () => {
    if (!user) return;
    try {
      const values = await form.validateFields();
      setEditLoading(true);
      const updateData: UserUpdate = {
        real_name: values.real_name,
        role: values.role,
        student_number: values.student_number || undefined,
        avatar_url: values.avatar_url || undefined,
      };
      await updateUser(user.id, updateData);
      message.success('用户信息更新成功');
      setEditVisible(false);
      fetchUser();
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) return;
      const msg = err instanceof Error ? err.message : '更新失败';
      message.error(msg);
    } finally {
      setEditLoading(false);
    }
  };

  const scoreColumns: ColumnsType<ScoreResponse> = [
    {
      title: '学科',
      dataIndex: 'subject_id',
      key: 'subject_id',
      width: 120,
      render: (id: number) => {
        const subject = SUBJECT_LIST.find((s) => s.id === id);
        return subject ? subject.name : `学科${id}`;
      },
    },
    {
      title: '成绩',
      dataIndex: 'score_value',
      key: 'score_value',
      width: 100,
      render: (val: number, record: ScoreResponse) => (
        <span className="font-medium">{formatScore(val)} / {record.total_score}</span>
      ),
    },
    {
      title: '百分比',
      key: 'percentage',
      width: 100,
      render: (_: unknown, record: ScoreResponse) => {
        const pct = (record.score_value / record.total_score) * 100;
        return `${pct.toFixed(1)}%`;
      },
    },
    {
      title: '考试日期',
      dataIndex: 'exam_date',
      key: 'exam_date',
      width: 120,
      render: (val: string) => formatDate(val),
    },
    {
      title: '类型',
      dataIndex: 'exam_type',
      key: 'exam_type',
      width: 100,
      render: (val: string) => {
        const labels: Record<string, string> = {
          quiz: '测验', midterm: '期中', final: '期末',
          practice: '练习', other: '其他',
        };
        return <Tag>{labels[val] || val}</Tag>;
      },
    },
  ];

  // Loading state
  if (loading) {
    return (
      <div className="p-6">
        <LoadingSkeleton rows={6} avatar />
      </div>
    );
  }

  // Error / not found
  if (error || !user) {
    return (
      <div className="p-6">
        <Card>
          <EmptyState
            description={error || '用户不存在'}
            actionLabel="返回用户列表"
            onAction={() => navigate('/users/list')}
          />
        </Card>
      </div>
    );
  }

  const isStudent = user.role === 'student';
  const isTeacher = user.role === 'teacher';

  const tabItems = [
    {
      key: 'info',
      label: '基本信息',
      icon: <UserOutlined />,
      children: (
        <Card className="mt-4">
          <Descriptions bordered column={{ xs: 1, sm: 2 }} size="middle">
            <Descriptions.Item label="用户ID">{user.id}</Descriptions.Item>
            <Descriptions.Item label="用户名">{user.username}</Descriptions.Item>
            <Descriptions.Item label="姓名">{user.real_name}</Descriptions.Item>
            <Descriptions.Item label="角色">
              <Tag color={ROLE_COLORS[user.role]}>{ROLE_LABELS[user.role]}</Tag>
            </Descriptions.Item>
            {user.student_number && (
              <Descriptions.Item label="学号">{user.student_number}</Descriptions.Item>
            )}
            <Descriptions.Item label="创建时间">
              {formatDate(user.created_at, 'YYYY-MM-DD HH:mm')}
            </Descriptions.Item>
            <Descriptions.Item label="更新时间">
              {formatDate(user.updated_at, 'YYYY-MM-DD HH:mm')}
            </Descriptions.Item>
            {user.avatar_url && (
              <Descriptions.Item label="头像URL" span={2}>
                <Text copyable className="text-xs">{user.avatar_url}</Text>
              </Descriptions.Item>
            )}
          </Descriptions>
        </Card>
      ),
    },
    ...(isStudent
      ? [
          {
            key: 'scores',
            label: '成绩记录',
            icon: <FileTextOutlined />,
            children: (
              <Card className="mt-4">
                <Table<ScoreResponse>
                  columns={scoreColumns}
                  dataSource={scores}
                  rowKey="id"
                  loading={scoresLoading}
                  pagination={{
                    current: scoresPage,
                    pageSize: scoresPageSize,
                    total: scoresTotal,
                    showTotal: (t: number) => `共 ${t} 条成绩`,
                    size: 'small',
                    onChange: (p: number, ps: number) => {
                      setScoresPage(p);
                      setScoresPageSize(ps);
                    },
                  }}
                  locale={{ emptyText: <EmptyState description="暂无成绩记录" /> }}
                />
              </Card>
            ),
          },
          {
            key: 'analytics',
            label: '分析报告',
            icon: <BarChartOutlined />,
            children: (
              <Card className="mt-4">
                {analyticsSummary ? (
                  <div>
                    <div className="grid grid-cols-2 md:grid-cols-4 gap-4 mb-6">
                      <Card size="small" className="text-center">
                        <div className="text-2xl font-bold text-blue-600">{analyticsSummary.totalExams}</div>
                        <div className="text-gray-500 text-sm">考试次数</div>
                      </Card>
                      <Card size="small" className="text-center">
                        <div className="text-2xl font-bold text-green-600">{analyticsSummary.averageScore}</div>
                        <div className="text-gray-500 text-sm">平均分</div>
                      </Card>
                      <Card size="small" className="text-center">
                        <div className="text-2xl font-bold text-amber-600">{analyticsSummary.highestScore}</div>
                        <div className="text-gray-500 text-sm">最高分</div>
                      </Card>
                      <Card size="small" className="text-center">
                        <div className="text-2xl font-bold text-red-600">{analyticsSummary.lowestScore}</div>
                        <div className="text-gray-500 text-sm">最低分</div>
                      </Card>
                    </div>
                    <Space direction="vertical" size="middle" className="w-full">
                      <Button
                        type="primary"
                        onClick={() => navigate(`/analytics/student?student_id=${user.id}`)}
                      >
                        查看详细分析报告
                      </Button>
                    </Space>
                  </div>
                ) : (
                  <EmptyState description="暂无分析数据" />
                )}
              </Card>
            ),
          },
        ]
      : []),
    ...(isStudent || isTeacher
      ? [
          {
            key: 'notes',
            label: '笔记',
            icon: <BookOutlined />,
            children: (
              <Card className="mt-4">
                <EmptyState
                  description="查看该用户的笔记"
                  actionLabel="前往笔记浏览"
                  onAction={() => navigate(`/notes/browse?user_id=${user.id}`)}
                />
              </Card>
            ),
          },
        ]
      : []),
  ];

  return (
    <div className="p-6">
      {/* Header */}
      <Card className="mb-4">
        <div className="flex flex-col sm:flex-row items-start sm:items-center gap-4">
          <Avatar
            size={80}
            src={user.avatar_url}
            icon={!user.avatar_url ? <UserOutlined /> : undefined}
            className="flex-shrink-0"
          />
          <div className="flex-1 min-w-0">
            <div className="flex items-center gap-3 flex-wrap">
              <Title level={3} className="!mb-0">{user.real_name}</Title>
              <Tag color={ROLE_COLORS[user.role]} className="text-sm">
                {ROLE_LABELS[user.role]}
              </Tag>
            </div>
            <div className="text-gray-500 mt-1">
              <Space size="middle">
                <span>@{user.username}</span>
                {user.student_number && <span>学号: {user.student_number}</span>}
                <span>创建于 {formatDate(user.created_at)}</span>
              </Space>
            </div>
          </div>
          <Space>
            <Button icon={<ArrowLeftOutlined />} onClick={() => navigate('/users/list')}>
              返回列表
            </Button>
            <Button type="primary" icon={<EditOutlined />} onClick={openEditModal}>
              编辑
            </Button>
          </Space>
        </div>
      </Card>

      {/* Tabs */}
      <Tabs defaultActiveKey="info" items={tabItems} />

      {/* Edit Modal */}
      <Modal
        title="编辑用户信息"
        open={editVisible}
        onCancel={() => setEditVisible(false)}
        onOk={handleEditSubmit}
        confirmLoading={editLoading}
        destroyOnClose
        okText="保存"
        cancelText="取消"
      >
        <Form<EditFormValues> form={form} layout="vertical" preserve={false}>
          <Form.Item
            name="real_name"
            label="姓名"
            rules={[{ required: true, message: '请输入姓名' }]}
          >
            <Input placeholder="请输入真实姓名" maxLength={128} />
          </Form.Item>

          <Form.Item
            name="role"
            label="角色"
            rules={[{ required: true, message: '请选择角色' }]}
          >
            <Select
              options={Object.entries(ROLE_LABELS).map(([key, label]) => ({
                value: key,
                label,
              }))}
            />
          </Form.Item>

          <Form.Item noStyle shouldUpdate={(prev, cur) => prev.role !== cur.role}>
            {({ getFieldValue }) =>
              getFieldValue('role') === 'student' ? (
                <Form.Item name="student_number" label="学号">
                  <Input placeholder="请输入学号" maxLength={32} />
                </Form.Item>
              ) : null
            }
          </Form.Item>

          <Form.Item name="avatar_url" label="头像链接">
            <Input placeholder="请输入头像URL（可选）" />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
