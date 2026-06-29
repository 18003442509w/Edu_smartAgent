import { useState, useEffect, useCallback } from 'react';
import {
  Table, Input, Select, Button, Card, Modal, Form, Popconfirm,
  Space, Tag, message, Row, Col, Radio,
} from 'antd';
import {
  PlusOutlined, EditOutlined, DeleteOutlined, SearchOutlined,
  UserOutlined, ReloadOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import { listUsers, createUser, updateUser, deleteUser } from '@/api/users';
import type { UserResponse, UserCreate, UserUpdate, PaginatedResponse } from '@/types/api';
import { usePermission } from '@/hooks/usePermission';
import { ROLE_LABELS, ROLE_COLORS } from '@/utils/constants';
import { formatDate } from '@/utils/format';
import { validateUsername, validatePassword, validateRealName, validateStudentNumber } from '@/utils/validation';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';

const ROLE_OPTIONS = [
  { label: '全部', value: '' },
  { label: '管理员', value: 'admin' },
  { label: '教师', value: 'teacher' },
  { label: '学生', value: 'student' },
  { label: '家长', value: 'parent' },
];

interface UserFormValues {
  username: string;
  password: string;
  real_name: string;
  role: 'admin' | 'teacher' | 'student' | 'parent';
  student_number?: string;
  avatar_url?: string;
}

export default function UserList() {
  const { canManageUsers } = usePermission();
  const [users, setUsers] = useState<UserResponse[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [searchText, setSearchText] = useState('');
  const [roleFilter, setRoleFilter] = useState('');
  const [modalVisible, setModalVisible] = useState(false);
  const [editingUser, setEditingUser] = useState<UserResponse | null>(null);
  const [modalLoading, setModalLoading] = useState(false);
  const [form] = Form.useForm<UserFormValues>();

  const fetchUsers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params: Record<string, unknown> = { page, page_size: pageSize };
      if (roleFilter) params.role = roleFilter;
      if (searchText) params.search = searchText;
      const res: PaginatedResponse<UserResponse> = await listUsers(params);
      setUsers(res.items);
      setTotal(res.total);
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : '获取用户列表失败';
      setError(message);
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, roleFilter, searchText]);

  useEffect(() => {
    fetchUsers();
  }, [fetchUsers]);

  const handleSearch = (value: string) => {
    setSearchText(value);
    setPage(1);
  };

  const handleRoleChange = (e: unknown) => {
    setRoleFilter((e as { target: { value: string } }).target.value);
    setPage(1);
  };

  const openCreateModal = () => {
    setEditingUser(null);
    form.resetFields();
    setModalVisible(true);
  };

  const openEditModal = (user: UserResponse) => {
    setEditingUser(user);
    form.setFieldsValue({
      username: user.username,
      real_name: user.real_name,
      role: user.role,
      student_number: user.student_number || undefined,
      avatar_url: user.avatar_url || undefined,
      password: '',
    });
    setModalVisible(true);
  };

  const handleModalSubmit = async () => {
    try {
      const values = await form.validateFields();
      setModalLoading(true);

      if (editingUser) {
        const updateData: UserUpdate = {
          real_name: values.real_name,
          role: values.role,
          student_number: values.student_number || undefined,
          avatar_url: values.avatar_url || undefined,
        };
        await updateUser(editingUser.id, updateData);
        message.success('用户更新成功');
      } else {
        const createData: UserCreate = {
          username: values.username,
          password: values.password,
          real_name: values.real_name,
          role: values.role,
          student_number: values.student_number || undefined,
          avatar_url: values.avatar_url || undefined,
        };
        await createUser(createData);
        message.success('用户创建成功');
      }
      setModalVisible(false);
      fetchUsers();
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) {
        return; // Form validation error, antd handles display
      }
      const msg = err instanceof Error ? err.message : '操作失败';
      message.error(msg);
    } finally {
      setModalLoading(false);
    }
  };

  const handleDelete = async (userId: number) => {
    try {
      await deleteUser(userId);
      message.success('用户删除成功');
      fetchUsers();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '删除失败';
      message.error(msg);
    }
  };

  const columns: ColumnsType<UserResponse> = [
    {
      title: '用户名',
      dataIndex: 'username',
      key: 'username',
      width: 140,
    },
    {
      title: '姓名',
      dataIndex: 'real_name',
      key: 'real_name',
      width: 120,
    },
    {
      title: '角色',
      dataIndex: 'role',
      key: 'role',
      width: 100,
      render: (role: string) => (
        <Tag color={ROLE_COLORS[role] || 'default'}>
          {ROLE_LABELS[role] || role}
        </Tag>
      ),
    },
    {
      title: '班级',
      dataIndex: 'class_name',
      key: 'class_name',
      width: 120,
      render: (val: string | undefined) => val || '-',
    },
    {
      title: '学号',
      dataIndex: 'student_number',
      key: 'student_number',
      width: 120,
      render: (val: string | undefined) => val || '-',
    },
    {
      title: '创建时间',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 160,
      render: (val: string) => formatDate(val, 'YYYY-MM-DD HH:mm'),
    },
    {
      title: '操作',
      key: 'actions',
      width: 140,
      fixed: 'right',
      render: (_: unknown, record: UserResponse) => (
        <Space size="small">
          <Button
            type="link"
            size="small"
            icon={<EditOutlined />}
            onClick={() => openEditModal(record)}
          >
            编辑
          </Button>
          <Popconfirm
            title="确定删除该用户？"
            description="此操作不可撤销"
            onConfirm={() => handleDelete(record.id)}
            okText="确定"
            cancelText="取消"
          >
            <Button type="link" size="small" danger icon={<DeleteOutlined />}>
              删除
            </Button>
          </Popconfirm>
        </Space>
      ),
    },
  ];

  if (!canManageUsers) {
    return (
      <div className="flex items-center justify-center min-h-[400px]">
        <EmptyState description="您没有权限访问此页面" />
      </div>
    );
  }

  return (
    <div className="p-6">
      <Card>
        {/* Header */}
        <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
          <h1 className="text-xl font-semibold m-0">用户管理</h1>
          <Space>
            <Button icon={<ReloadOutlined />} onClick={fetchUsers} loading={loading}>
              刷新
            </Button>
            <Button type="primary" icon={<PlusOutlined />} onClick={openCreateModal}>
              添加用户
            </Button>
          </Space>
        </div>

        {/* Filters */}
        <Row gutter={[16, 16]} className="mb-4">
          <Col xs={24} md={12}>
            <Input.Search
              placeholder="搜索用户名或姓名"
              allowClear
              enterButton={<SearchOutlined />}
              onSearch={handleSearch}
              onChange={(e) => { if (!e.target.value) handleSearch(''); }}
            />
          </Col>
          <Col xs={24} md={12}>
            <Radio.Group
              options={ROLE_OPTIONS}
              value={roleFilter}
              onChange={handleRoleChange}
              optionType="button"
              buttonStyle="solid"
              size="middle"
            />
          </Col>
        </Row>

        {/* Table */}
        {loading && users.length === 0 ? (
          <LoadingSkeleton rows={8} avatar={false} />
        ) : error ? (
          <EmptyState
            description={error}
            actionLabel="重试"
            onAction={fetchUsers}
          />
        ) : users.length === 0 ? (
          <EmptyState description="暂无用户数据" actionLabel="添加用户" onAction={openCreateModal} />
        ) : (
          <Table<UserResponse>
            columns={columns}
            dataSource={users}
            rowKey="id"
            loading={loading}
            scroll={{ x: 900 }}
            pagination={{
              current: page,
              pageSize,
              total,
              showSizeChanger: true,
              showTotal: (t) => `共 ${t} 条`,
              pageSizeOptions: ['10', '20', '50', '100'],
              onChange: (p, ps) => {
                setPage(p);
                setPageSize(ps);
              },
            }}
          />
        )}
      </Card>

      {/* Add/Edit Modal */}
      <Modal
        title={editingUser ? '编辑用户' : '添加用户'}
        open={modalVisible}
        onCancel={() => setModalVisible(false)}
        onOk={handleModalSubmit}
        confirmLoading={modalLoading}
        destroyOnClose
        width={520}
        okText="保存"
        cancelText="取消"
      >
        <Form<UserFormValues>
          form={form}
          layout="vertical"
          preserve={false}
          initialValues={{ role: 'student' }}
        >
          <Form.Item
            name="username"
            label="用户名"
            rules={[
              { required: true, message: '请输入用户名' },
              {
                validator: async (_, value: string) => {
                  if (value && !validateUsername(value).valid) {
                    return Promise.reject(new Error(validateUsername(value).message));
                  }
                },
              },
            ]}
          >
            <Input
              prefix={<UserOutlined />}
              placeholder="请输入用户名"
              disabled={!!editingUser}
              maxLength={64}
            />
          </Form.Item>

          {!editingUser && (
            <Form.Item
              name="password"
              label="密码"
              rules={[
                { required: true, message: '请输入密码' },
                {
                  validator: async (_, value: string) => {
                    if (value && !validatePassword(value).valid) {
                      return Promise.reject(new Error(validatePassword(value).message));
                    }
                  },
                },
              ]}
            >
              <Input.Password placeholder="请输入密码" maxLength={128} />
            </Form.Item>
          )}

          <Form.Item
            name="real_name"
            label="姓名"
            rules={[
              { required: true, message: '请输入姓名' },
              {
                validator: async (_, value: string) => {
                  if (value && !validateRealName(value).valid) {
                    return Promise.reject(new Error(validateRealName(value).message));
                  }
                },
              },
            ]}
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
              placeholder="请选择用户角色"
            />
          </Form.Item>

          <Form.Item noStyle shouldUpdate={(prev, cur) => prev.role !== cur.role}>
            {({ getFieldValue }) =>
              getFieldValue('role') === 'student' ? (
                <Form.Item
                  name="student_number"
                  label="学号"
                  rules={[
                    {
                      validator: async (_, value: string) => {
                        if (value && !validateStudentNumber(value).valid) {
                          return Promise.reject(new Error(validateStudentNumber(value).message));
                        }
                      },
                    },
                  ]}
                >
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
