import { useState, useEffect, useCallback, useMemo } from 'react';
import {
  Table,
  Select,
  Tag,
  Button,
  Modal,
  Popconfirm,
  Space,
  List,
  Statistic,
  Row,
  Col,
  Card,
  Alert,
  Typography,
  message,
} from 'antd';
import {
  WarningOutlined,
  CheckCircleOutlined,
  ExclamationCircleOutlined,
  CloseCircleOutlined,
  FileTextOutlined,
  BellOutlined,
  SafetyOutlined,
} from '@ant-design/icons';
import type { ColumnsType } from 'antd/es/table';

import {
  getEarlyWarnings,
  resolveWarning,
  generateIntervention,
} from '@/api/analytics';
import type { EarlyWarningItem } from '@/types/education';
import StatusBadge from '@/components/common/StatusBadge';
import EmptyState from '@/components/common/EmptyState';
import {
  RISK_LEVEL_LABELS,
  RISK_LEVEL_COLORS,
} from '@/utils/constants';
import { formatDate, truncate } from '@/utils/format';

const { Text, Title, Paragraph } = Typography;

// ── Risk level filter options ────────────────────────────────────
const RISK_OPTIONS = [
  { value: '', label: '全部' },
  { value: 'high', label: '高风险' },
  { value: 'medium', label: '中风险' },
  { value: 'low', label: '低风险' },
];

const RESOLVE_OPTIONS = [
  { value: undefined as boolean | undefined, label: '全部' },
  { value: false, label: '未处理' },
  { value: true, label: '已处理' },
];

// ── Risk level row class mapping ─────────────────────────────────
const RISK_ROW_CLASS: Record<string, string> = {
  high: 'bg-red-50',
  medium: 'bg-amber-50',
  low: '',
};

// ── Component ────────────────────────────────────────────────────
export default function EarlyWarningPage() {
  // ── State ──────────────────────────────────────────────────────
  const [warnings, setWarnings] = useState<EarlyWarningItem[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Filters
  const [riskFilter, setRiskFilter] = useState<string>('');
  const [resolvedFilter, setResolvedFilter] = useState<boolean | undefined>(
    undefined,
  );

  // Pagination
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(10);

  // Modal state
  const [modalVisible, setModalVisible] = useState(false);
  const [interventionPlan, setInterventionPlan] = useState('');
  const [interventionActions, setInterventionActions] = useState<string[]>([]);
  const [interventionLoading, setInterventionLoading] = useState(false);

  // Expanded rows
  const [expandedRowKeys, setExpandedRowKeys] = useState<number[]>([]);

  // ── Fetch data ─────────────────────────────────────────────────
  const fetchWarnings = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const params: {
        risk_level?: string;
        is_resolved?: boolean;
        page: number;
        page_size: number;
      } = { page, page_size: pageSize };
      if (riskFilter) params.risk_level = riskFilter;
      if (resolvedFilter !== undefined) params.is_resolved = resolvedFilter;
      const data = await getEarlyWarnings(params);
      setWarnings(data.items);
      setTotal(data.total);
    } catch {
      setError('获取预警数据失败');
      setWarnings([]);
    } finally {
      setLoading(false);
    }
  }, [page, pageSize, riskFilter, resolvedFilter]);

  useEffect(() => {
    fetchWarnings();
  }, [fetchWarnings]);

  // ── Handlers ────────────────────────────────────────────────────
  const handleRiskFilterChange = useCallback((value: string) => {
    setRiskFilter(value);
    setPage(1);
  }, []);

  const handleResolvedFilterChange = useCallback(
    (value: boolean | undefined) => {
      setResolvedFilter(value);
      setPage(1);
    },
    [],
  );

  const handleResolveWarning = useCallback(
    async (warningId: number) => {
      try {
        await resolveWarning(warningId);
        message.success('已标记为已处理');
        fetchWarnings();
      } catch {
        message.error('处理失败，请重试');
      }
    },
    [fetchWarnings],
  );

  const handleGenerateIntervention = useCallback(
    async (warningId: number) => {
      setInterventionLoading(true);
      try {
        const result = await generateIntervention(warningId);
        setInterventionPlan(result.intervention_plan);
        setInterventionActions(result.suggested_actions);
        setModalVisible(true);
      } catch {
        message.error('生成干预方案失败');
      } finally {
        setInterventionLoading(false);
      }
    },
    [],
  );

  const handleCloseModal = useCallback(() => {
    setModalVisible(false);
  }, []);

  // ── Computed stats ─────────────────────────────────────────────
  const stats = useMemo(() => {
    // These are total-level stats — ideally from a summary endpoint,
    // but we compute from the current page's dataset as a best effort.
    const highCount = warnings.filter((w) => w.risk_level === 'high').length;
    const mediumCount = warnings.filter(
      (w) => w.risk_level === 'medium',
    ).length;
    const resolvedCount = warnings.filter((w) => w.is_resolved).length;
    const resolutionRate =
      warnings.length > 0
        ? Math.round((resolvedCount / warnings.length) * 100)
        : 0;

    return {
      total,
      highCount,
      mediumCount,
      resolutionRate,
    };
  }, [warnings, total]);

  // ── Table columns ──────────────────────────────────────────────
  const columns = useMemo<ColumnsType<EarlyWarningItem>>(
    () => [
      {
        title: '学生姓名',
        dataIndex: 'student_name',
        key: 'student_name',
        width: 120,
        render: (name: string) => <Text strong>{name}</Text>,
      },
      {
        title: '班级',
        dataIndex: 'class_name',
        key: 'class_name',
        width: 100,
        render: (name: string) => <Text>{name || '-'}</Text>,
      },
      {
        title: '风险等级',
        dataIndex: 'risk_level',
        key: 'risk_level',
        width: 110,
        align: 'center',
        render: (level: string) => (
          <Tag
            color={
              level === 'high'
                ? 'red'
                : level === 'medium'
                  ? 'orange'
                  : 'green'
            }
          >
            {RISK_LEVEL_LABELS[level] || level}
          </Tag>
        ),
      },
      {
        title: '类别',
        dataIndex: 'category',
        key: 'category',
        width: 100,
        render: (cat: string) => <Tag>{cat}</Tag>,
      },
      {
        title: '描述',
        dataIndex: 'description',
        key: 'description',
        ellipsis: true,
        render: (desc: string) => (
          <Text
            ellipsis={{ tooltip: desc }}
            style={{ maxWidth: 300 }}
          >
            {truncate(desc, 60)}
          </Text>
        ),
      },
      {
        title: '创建时间',
        dataIndex: 'created_at',
        key: 'created_at',
        width: 130,
        render: (date: string) => (
          <Text type="secondary" className="text-xs">
            {formatDate(date, 'YYYY-MM-DD HH:mm')}
          </Text>
        ),
        sorter: (a, b) =>
          new Date(a.created_at).getTime() - new Date(b.created_at).getTime(),
      },
      {
        title: '状态',
        dataIndex: 'is_resolved',
        key: 'is_resolved',
        width: 100,
        align: 'center',
        render: (resolved: boolean) =>
          resolved ? (
            <StatusBadge status="success" label="已处理" />
          ) : (
            <StatusBadge status="warning" label="待处理" />
          ),
      },
      {
        title: '操作',
        key: 'actions',
        width: 240,
        align: 'center',
        render: (_: unknown, record: EarlyWarningItem) => (
          <Space size="small">
            {!record.is_resolved && (
              <Popconfirm
                title="确认标记已处理"
                description="确定要将此预警标记为已处理吗？"
                onConfirm={() => handleResolveWarning(record.id)}
                okText="确定"
                cancelText="取消"
                okButtonProps={{ danger: true }}
              >
                <Button
                  type="link"
                  size="small"
                  icon={<CheckCircleOutlined />}
                  danger
                >
                  标记已处理
                </Button>
              </Popconfirm>
            )}
            <Button
              type="link"
              size="small"
              icon={<FileTextOutlined />}
              loading={interventionLoading}
              onClick={() => handleGenerateIntervention(record.id)}
            >
              生成方案
            </Button>
          </Space>
        ),
      },
    ],
    [handleResolveWarning, handleGenerateIntervention, interventionLoading],
  );

  // ── Expandable row render ──────────────────────────────────────
  const expandedRowRender = useCallback(
    (record: EarlyWarningItem) => (
      <div className="p-4 space-y-4">
        {/* Risk factors */}
        <div>
          <Text strong className="block mb-2">
            <ExclamationCircleOutlined className="mr-1" />
            风险因素:
          </Text>
          <List
            size="small"
            dataSource={record.factors}
            renderItem={(factor, idx) => (
              <List.Item>
                <Tag
                  color={
                    record.risk_level === 'high'
                      ? 'red'
                      : record.risk_level === 'medium'
                        ? 'orange'
                        : 'green'
                  }
                  className="mr-2"
                >
                  {idx + 1}
                </Tag>
                {factor}
              </List.Item>
            )}
            locale={{ emptyText: '暂无风险因素' }}
          />
        </div>

        {/* Suggested interventions */}
        <div>
          <Text strong className="block mb-2">
            <SafetyOutlined className="mr-1" />
            建议干预措施:
          </Text>
          <List
            size="small"
            dataSource={record.suggested_interventions}
            renderItem={(item, idx) => (
              <List.Item>
                <Tag color="blue" className="mr-2">
                  {idx + 1}
                </Tag>
                {item}
              </List.Item>
            )}
            locale={{ emptyText: '暂无建议干预措施' }}
          />
        </div>

        {/* Generate intervention button */}
        <div className="pt-2">
          <Button
            type="primary"
            icon={<FileTextOutlined />}
            loading={interventionLoading}
            onClick={() => handleGenerateIntervention(record.id)}
          >
            生成干预方案
          </Button>
        </div>
      </div>
    ),
    [handleGenerateIntervention, interventionLoading],
  );

  // ── Render ──────────────────────────────────────────────────────
  return (
    <div className="p-6 max-w-7xl mx-auto space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <Title level={3} className="!mb-1">
            <BellOutlined className="mr-2" />
            早期预警
          </Title>
          <Text type="secondary">
            监控学生学业风险，及时发现并干预潜在问题
          </Text>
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

      {/* Stats summary */}
      <Row gutter={[16, 16]}>
        <Col xs={12} sm={6}>
          <Card className="!rounded-xl shadow-sm text-center">
            <Statistic
              title="预警总数"
              value={stats.total}
              prefix={<WarningOutlined />}
              valueStyle={{ color: '#EF4444' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={6}>
          <Card className="!rounded-xl shadow-sm text-center">
            <Statistic
              title="高风险"
              value={stats.highCount}
              prefix={<CloseCircleOutlined />}
              valueStyle={{ color: '#EF4444' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={6}>
          <Card className="!rounded-xl shadow-sm text-center">
            <Statistic
              title="中风险"
              value={stats.mediumCount}
              prefix={<ExclamationCircleOutlined />}
              valueStyle={{ color: '#F59E0B' }}
            />
          </Card>
        </Col>
        <Col xs={12} sm={6}>
          <Card className="!rounded-xl shadow-sm text-center">
            <Statistic
              title="处理率"
              value={stats.resolutionRate}
              suffix="%"
              prefix={<CheckCircleOutlined />}
              valueStyle={{ color: '#22C55E' }}
            />
          </Card>
        </Col>
      </Row>

      {/* Filters */}
      <div className="flex gap-3 items-center bg-white rounded-xl shadow-sm p-4">
        <Text type="secondary" className="whitespace-nowrap text-sm">
          风险等级:
        </Text>
        <Select
          value={riskFilter}
          onChange={handleRiskFilterChange}
          options={RISK_OPTIONS}
          style={{ width: 120 }}
        />
        <Text type="secondary" className="whitespace-nowrap text-sm ml-4">
          处理状态:
        </Text>
        <Select
          value={resolvedFilter}
          onChange={handleResolvedFilterChange}
          options={RESOLVE_OPTIONS}
          style={{ width: 120 }}
        />
      </div>

      {/* Alert table */}
      <Card className="!rounded-xl shadow-sm" bodyStyle={{ padding: 0 }}>
        <Table
          columns={columns}
          dataSource={warnings}
          rowKey="id"
          loading={loading}
          rowClassName={(record) => RISK_ROW_CLASS[record.risk_level] || ''}
          expandable={{
            expandedRowRender,
            expandedRowKeys,
            onExpandedRowsChange: (keys) =>
              setExpandedRowKeys(keys as number[]),
            rowExpandable: () => true,
          }}
          pagination={{
            current: page,
            pageSize,
            total,
            showSizeChanger: true,
            showTotal: (t) => `共 ${t} 条预警`,
            onChange: (p, ps) => {
              setPage(p);
              setPageSize(ps);
            },
          }}
          scroll={{ x: 1000 }}
          locale={{
            emptyText: <EmptyState description="暂无预警信息" />,
          }}
          size="middle"
        />
      </Card>

      {/* Intervention modal */}
      <Modal
        title={
          <span>
            <FileTextOutlined className="mr-2" />
            干预方案
          </span>
        }
        open={modalVisible}
        onCancel={handleCloseModal}
        footer={[
          <Button key="close" onClick={handleCloseModal}>
            关闭
          </Button>,
          <Button
            key="print"
            type="primary"
            onClick={() => window.print()}
          >
            打印方案
          </Button>,
        ]}
        width={720}
        centered
      >
        <div className="space-y-4 py-2">
          {/* Intervention plan */}
          <div>
            <Text strong className="block mb-2 text-lg">
              干预计划:
            </Text>
            <div className="bg-blue-50 rounded-xl p-4 border border-blue-100">
              <Paragraph className="!mb-0 whitespace-pre-wrap text-slate-700 leading-relaxed">
                {interventionPlan}
              </Paragraph>
            </div>
          </div>

          {/* Suggested actions */}
          {interventionActions.length > 0 && (
            <div>
              <Text strong className="block mb-2 text-lg">
                建议行动:
              </Text>
              <List
                dataSource={interventionActions}
                renderItem={(action, idx) => (
                  <List.Item>
                    <div className="flex items-start gap-2 w-full">
                      <Tag color="blue" className="mt-0.5">
                        步骤 {idx + 1}
                      </Tag>
                      <Text>{action}</Text>
                    </div>
                  </List.Item>
                )}
              />
            </div>
          )}
        </div>
      </Modal>
    </div>
  );
}
