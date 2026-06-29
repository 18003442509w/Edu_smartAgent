import { useState, useEffect, useCallback } from 'react';
import {
  Card, Button, Modal, Form, Input, InputNumber, Select, Table,
  message, Popconfirm, Space, Row, Col, Tag, Typography, Empty,
} from 'antd';
import {
  PlusOutlined, TeamOutlined, DeleteOutlined, UserAddOutlined,
  ReloadOutlined, BankOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';
import {
  getClasses, createClass, getClassStudents, enrollStudent, removeStudent,
  listUsers,
} from '@/api/users';
import type { ClassResponse, ClassCreate, UserResponse, PaginatedResponse } from '@/types/api';
import { formatDate } from '@/utils/format';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import EmptyState from '@/components/common/EmptyState';

const { Title, Text } = Typography;

interface ClassFormValues {
  name: string;
  grade: number;
  academic_year: string;
  head_teacher_id?: number;
}

export default function ClassManager() {
  const [classes, setClasses] = useState<ClassResponse[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Add class modal
  const [addModalVisible, setAddModalVisible] = useState(false);
  const [addLoading, setAddLoading] = useState(false);
  const [form] = Form.useForm<ClassFormValues>();

  // Teacher list for head_teacher select
  const [teachers, setTeachers] = useState<UserResponse[]>([]);

  // Student list modal
  const [studentModalVisible, setStudentModalVisible] = useState(false);
  const [selectedClass, setSelectedClass] = useState<ClassResponse | null>(null);
  const [students, setStudents] = useState<UserResponse[]>([]);
  const [studentsLoading, setStudentsLoading] = useState(false);

  // Add student to class
  const [addStudentVisible, setAddStudentVisible] = useState(false);
  const [availableStudents, setAvailableStudents] = useState<UserResponse[]>([]);
  const [selectedStudentId, setSelectedStudentId] = useState<number | null>(null);

  const fetchClasses = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await getClasses({});
      setClasses(Array.isArray(res) ? res : []);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '获取班级列表失败';
      setError(msg);
    } finally {
      setLoading(false);
    }
  }, []);

  const fetchTeachers = useCallback(async () => {
    try {
      const res: PaginatedResponse<UserResponse> = await listUsers({
        role: 'teacher',
        page: 1,
        page_size: 200,
      });
      setTeachers(res.items);
    } catch {
      // Silently handle
    }
  }, []);

  useEffect(() => {
    fetchClasses();
    fetchTeachers();
  }, [fetchClasses, fetchTeachers]);

  const handleAddClass = async () => {
    try {
      const values = await form.validateFields();
      setAddLoading(true);
      const data: ClassCreate = {
        name: values.name,
        grade: values.grade,
        academic_year: values.academic_year,
        head_teacher_id: values.head_teacher_id,
      };
      await createClass(data);
      message.success('班级创建成功');
      setAddModalVisible(false);
      form.resetFields();
      fetchClasses();
    } catch (err: unknown) {
      if (err && typeof err === 'object' && 'errorFields' in err) return;
      const msg = err instanceof Error ? err.message : '创建班级失败';
      message.error(msg);
    } finally {
      setAddLoading(false);
    }
  };

  const openStudentList = async (cls: ClassResponse) => {
    setSelectedClass(cls);
    setStudentModalVisible(true);
    setStudentsLoading(true);
    try {
      const res = await getClassStudents(cls.id);
      setStudents(Array.isArray(res) ? res : []);
    } catch {
      message.error('获取学生列表失败');
      setStudents([]);
    } finally {
      setStudentsLoading(false);
    }
  };

  const handleRemoveStudent = async (studentId: number) => {
    if (!selectedClass) return;
    try {
      await removeStudent(selectedClass.id, studentId);
      message.success('学生已移除');
      setStudents((prev) => prev.filter((s) => s.id !== studentId));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '移除学生失败';
      message.error(msg);
    }
  };

  const openAddStudent = async () => {
    if (!selectedClass) return;
    setAddStudentVisible(true);
    setSelectedStudentId(null);
    try {
      const res: PaginatedResponse<UserResponse> = await listUsers({
        role: 'student',
        page: 1,
        page_size: 500,
      });
      // Filter out students already in the class
      const existingIds = new Set(students.map((s) => s.id));
      setAvailableStudents(res.items.filter((u) => !existingIds.has(u.id)));
    } catch {
      setAvailableStudents([]);
    }
  };

  const handleEnrollStudent = async () => {
    if (!selectedClass || !selectedStudentId) return;
    try {
      await enrollStudent(selectedClass.id, selectedStudentId);
      message.success('学生添加成功');
      setAddStudentVisible(false);
      // Refresh student list
      const res = await getClassStudents(selectedClass.id);
      setStudents(Array.isArray(res) ? res : []);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '添加学生失败';
      message.error(msg);
    }
  };

  const studentColumns: ColumnsType<UserResponse> = [
    {
      title: '姓名',
      dataIndex: 'real_name',
      key: 'real_name',
    },
    {
      title: '学号',
      dataIndex: 'student_number',
      key: 'student_number',
      render: (val: string | undefined) => val || '-',
    },
    {
      title: '操作',
      key: 'actions',
      width: 100,
      render: (_: unknown, record: UserResponse) => (
        <Popconfirm
          title="确定从班级中移除该学生？"
          onConfirm={() => handleRemoveStudent(record.id)}
          okText="确定"
          cancelText="取消"
        >
          <Button type="link" size="small" danger icon={<DeleteOutlined />}>
            移除
          </Button>
        </Popconfirm>
      ),
    },
  ];

  return (
    <div className="p-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 mb-6">
        <div>
          <Title level={4} className="!mb-1">班级管理</Title>
          <Text type="secondary">管理学校班级及学生分班</Text>
        </div>
        <Space>
          <Button icon={<ReloadOutlined />} onClick={fetchClasses} loading={loading}>
            刷新
          </Button>
          <Button type="primary" icon={<PlusOutlined />} onClick={() => setAddModalVisible(true)}>
            添加班级
          </Button>
        </Space>
      </div>

      {/* Content */}
      {loading && classes.length === 0 ? (
        <Row gutter={[16, 16]}>
          {[1, 2, 3, 4].map((i) => (
            <Col xs={24} sm={12} lg={8} xl={6} key={i}>
              <LoadingSkeleton rows={4} />
            </Col>
          ))}
        </Row>
      ) : error ? (
        <Card>
          <EmptyState description={error} actionLabel="重试" onAction={fetchClasses} />
        </Card>
      ) : classes.length === 0 ? (
        <Card>
          <EmptyState
            description="暂无班级，请创建"
            actionLabel="添加班级"
            onAction={() => setAddModalVisible(true)}
          />
        </Card>
      ) : (
        <Row gutter={[16, 16]}>
          {classes.map((cls) => (
            <Col xs={24} sm={12} lg={8} xl={6} key={cls.id}>
              <Card
                hoverable
                className="h-full"
                onClick={() => openStudentList(cls)}
              >
                <div className="flex items-start gap-3">
                  <div className="flex-shrink-0 w-12 h-12 rounded-lg bg-blue-50 flex items-center justify-center">
                    <BankOutlined className="text-2xl text-blue-500" />
                  </div>
                  <div className="flex-1 min-w-0">
                    <Title level={5} className="!mb-1 !text-base">{cls.name}</Title>
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <Tag color="blue">{cls.grade}年级</Tag>
                      </div>
                      <Text type="secondary" className="text-xs block">
                        学年: {cls.academic_year}
                      </Text>
                      <div className="flex items-center gap-1 text-gray-500 text-xs">
                        <TeamOutlined />
                        <span>点击查看学生</span>
                      </div>
                      <Text type="secondary" className="text-xs block">
                        创建于 {formatDate(cls.created_at)}
                      </Text>
                    </div>
                  </div>
                </div>
              </Card>
            </Col>
          ))}
        </Row>
      )}

      {/* Add Class Modal */}
      <Modal
        title="添加班级"
        open={addModalVisible}
        onCancel={() => setAddModalVisible(false)}
        onOk={handleAddClass}
        confirmLoading={addLoading}
        destroyOnClose
        okText="创建"
        cancelText="取消"
      >
        <Form<ClassFormValues>
          form={form}
          layout="vertical"
          preserve={false}
          initialValues={{ grade: 1, academic_year: `${new Date().getFullYear()}-${new Date().getFullYear() + 1}` }}
        >
          <Form.Item
            name="name"
            label="班级名称"
            rules={[{ required: true, message: '请输入班级名称' }]}
          >
            <Input placeholder="例如: 高一(1)班" maxLength={64} />
          </Form.Item>

          <Form.Item
            name="grade"
            label="年级"
            rules={[{ required: true, message: '请选择年级' }]}
          >
            <InputNumber min={1} max={12} placeholder="1-12" className="w-full" />
          </Form.Item>

          <Form.Item
            name="academic_year"
            label="学年"
            rules={[{ required: true, message: '请输入学年' }]}
          >
            <Input placeholder="例如: 2025-2026" />
          </Form.Item>

          <Form.Item name="head_teacher_id" label="班主任">
            <Select
              allowClear
              placeholder="选择班主任（可选）"
              showSearch
              optionFilterProp="label"
              options={teachers.map((t) => ({
                value: t.id,
                label: `${t.real_name} (${t.username})`,
              }))}
            />
          </Form.Item>
        </Form>
      </Modal>

      {/* Student List Modal */}
      <Modal
        title={selectedClass ? `${selectedClass.name} - 学生列表` : '学生列表'}
        open={studentModalVisible}
        onCancel={() => setStudentModalVisible(false)}
        footer={null}
        width={700}
        destroyOnClose
      >
        <div className="mb-4">
          <Button
            type="primary"
            icon={<UserAddOutlined />}
            onClick={openAddStudent}
          >
            添加学生
          </Button>
        </div>

        {studentsLoading ? (
          <LoadingSkeleton rows={5} />
        ) : students.length === 0 ? (
          <Empty description="暂无学生" />
        ) : (
          <Table<UserResponse>
            columns={studentColumns}
            dataSource={students}
            rowKey="id"
            pagination={false}
            size="small"
          />
        )}
      </Modal>

      {/* Add Student to Class Modal */}
      <Modal
        title="添加学生到班级"
        open={addStudentVisible}
        onCancel={() => setAddStudentVisible(false)}
        onOk={handleEnrollStudent}
        okButtonProps={{ disabled: !selectedStudentId }}
        okText="添加"
        cancelText="取消"
        destroyOnClose
      >
        <Form layout="vertical">
          <Form.Item label="选择学生">
            <Select
              showSearch
              placeholder="搜索学生姓名或学号"
              optionFilterProp="label"
              value={selectedStudentId}
              onChange={(val) => setSelectedStudentId(val)}
              options={availableStudents.map((s) => ({
                value: s.id,
                label: `${s.real_name}${s.student_number ? ` (${s.student_number})` : ''}`,
              }))}
              className="w-full"
            />
          </Form.Item>
        </Form>
      </Modal>
    </div>
  );
}
