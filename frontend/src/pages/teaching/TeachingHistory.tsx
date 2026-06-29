import { useState, useEffect, useCallback } from 'react';
import {
  Table,
  Input,
  Tag,
  Button,
  Typography,
  Alert,
  Modal,
  Descriptions,
  Space,
  Tooltip,
} from 'antd';
import {
  SearchOutlined,
  EyeOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  ReloadOutlined,
  HistoryOutlined,
  RobotOutlined,
  ClockCircleOutlined,
  MessageOutlined,
  BarChartOutlined,
} from '@ant-design/icons';
import { getTeachingHistory } from '@/api/teaching';
import { formatDate, formatDuration, truncate } from '@/utils/format';
import { AGENT_NAMES, PAGE_SIZE_OPTIONS } from '@/utils/constants';
import EmptyState from '@/components/common/EmptyState';
import type { TeachingHistoryItem } from '@/types/agent';
import type { ColumnsType, TablePaginationConfig } from 'antd/es/table';
import type { SorterResult } from 'antd/es/table/interface';

const { Text, Title } = Typography;

export default function TeachingHistory() {
  const [historyItems, setHistoryItems] = useState<TeachingHistoryItem[]>([]);
  const [total, setTotal] = useState(0);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hasLoaded, setHasLoaded] = useState(false);

  // Query params
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(PAGE_SIZE_OPTIONS[1]); // default 20
  const [searchText, setSearchText] = useState('');
  const [sortOrder, setSortOrder] = useState<'descend' | 'ascend'>('descend');

  // Detail modal
  const [detailItem, setDetailItem] = useState<TeachingHistoryItem | null>(null);
  const [modalOpen, setModalOpen] = useState(false);

  // Filter items client-side by search text
  const filteredItems = historyItems.filter((item) => {
    if (!searchText.trim()) return true;
    const q = searchText.toLowerCase();
    return (
      (item.intent || '').toLowerCase().includes(q) ||
      (item.topic || '').toLowerCase().includes(q) ||
      (item.session_id || '').toLowerCase().includes(q)
    );
  });

  const fetchHistory = useCallback(async () => {
    setIsLoading(true);
    setError(null);

    try {
      const res = await getTeachingHistory(page, pageSize);
      setHistoryItems(res.items);
      setTotal(res.total);
      setHasLoaded(true);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '获取教学记录失败';
      setError(msg);
      setHistoryItems([]);
    } finally {
      setIsLoading(false);
    }
  }, [page, pageSize]);

  useEffect(() => {
    fetchHistory();
  }, [fetchHistory]);

  const handleRefresh = () => {
    fetchHistory();
  };

  const handleViewDetail = (record: TeachingHistoryItem) => {
    setDetailItem(record);
    setModalOpen(true);
  };

  const handleTableChange = (
    pagination: TablePaginationConfig,
    _filters: Record<string, unknown>,
    sorter: SorterResult<TeachingHistoryItem> | SorterResult<TeachingHistoryItem>[],
  ) => {
    if (pagination.current) setPage(pagination.current);
    if (pagination.pageSize) setPageSize(pagination.pageSize);

    const s = Array.isArray(sorter) ? sorter[0] : sorter;
    if (s.order) {
      setSortOrder(s.order === 'ascend' ? 'ascend' : 'descend');
    }
  };

  // Columns definition
  const columns: ColumnsType<TeachingHistoryItem> = [
    {
      title: '会话ID',
      dataIndex: 'session_id',
      key: 'session_id',
      width: 180,
      render: (val: string) => (
        <Tooltip title={val}>
          <Text code className="text-xs">
            {truncate(val || '—', 16)}
          </Text>
        </Tooltip>
      ),
    },
    {
      title: '主题',
      dataIndex: 'intent',
      key: 'intent',
      ellipsis: true,
      render: (_: string, record: TeachingHistoryItem) => (
        <div>
          <Text className="text-sm font-medium text-slate-700">
            {record.topic || record.intent || '未命名会话'}
          </Text>
          {record.topic && record.intent && record.topic !== record.intent && (
            <div>
              <Text type="secondary" className="text-xs">
                {record.intent}
              </Text>
            </div>
          )}
        </div>
      ),
    },
    {
      title: '日期',
      dataIndex: 'created_at',
      key: 'created_at',
      width: 120,
      sorter: true,
      defaultSortOrder: 'descend',
      sortOrder: sortOrder || undefined,
      render: (val: string) => (
        <span className="text-sm text-slate-600">{formatDate(val, 'YYYY-MM-DD')}</span>
      ),
    },
    {
      title: '耗时',
      dataIndex: 'latency_ms',
      key: 'latency_ms',
      width: 100,
      align: 'right',
      render: (val: number) => (
        <Tooltip title={`${val}ms`}>
          <span className="text-sm text-slate-600">
            {val ? formatDuration(val) : '—'}
          </span>
        </Tooltip>
      ),
    },
    {
      title: '消息数',
      dataIndex: 'message_count',
      key: 'message_count',
      width: 80,
      align: 'center',
      render: (val: number) => (
        <Tag color="blue" className="!rounded-full">
          {val ?? '—'}
        </Tag>
      ),
    },
    {
      title: '状态',
      dataIndex: 'success',
      key: 'success',
      width: 90,
      align: 'center',
      render: (val: boolean | undefined) =>
        val !== undefined ? (
          val ? (
            <Tag icon={<CheckCircleOutlined />} color="success">
              成功
            </Tag>
          ) : (
            <Tag icon={<CloseCircleOutlined />} color="error">
              失败
            </Tag>
          )
        ) : (
          <Tag>未知</Tag>
        ),
    },
    {
      title: '操作',
      key: 'action',
      width: 100,
      align: 'center',
      render: (_: unknown, record: TeachingHistoryItem) => (
        <Button
          type="link"
          icon={<EyeOutlined />}
          onClick={() => handleViewDetail(record)}
          className="!text-indigo-500"
        >
          查看详情
        </Button>
      ),
    },
  ];

  return (
    <div className="h-full overflow-y-auto">
      <div className="px-6 py-6 max-w-7xl mx-auto">
        {/* Header */}
        <div className="flex items-center justify-between mb-6 flex-wrap gap-3">
          <div>
            <Title level={4} className="!mb-1">
              <HistoryOutlined className="mr-2 text-indigo-500" />
              教学历史记录
            </Title>
            <Text type="secondary">查看所有教学会话的历史记录和详情</Text>
          </div>
          <Space>
            <Input.Search
              placeholder="搜索主题或关键词..."
              allowClear
              value={searchText}
              onChange={(e) => setSearchText(e.target.value)}
              onSearch={(v) => setSearchText(v)}
              prefix={<SearchOutlined />}
              className="w-64"
            />
            <Button
              icon={<ReloadOutlined />}
              onClick={handleRefresh}
              loading={isLoading}
              className="!rounded-lg"
            >
              刷新
            </Button>
          </Space>
        </div>

        {/* Error Alert */}
        {error && (
          <Alert
            type="error"
            message="加载失败"
            description={error}
            showIcon
            closable
            onClose={() => setError(null)}
            className="mb-6"
          />
        )}

        {/* Empty State */}
        {!isLoading && hasLoaded && historyItems.length === 0 && (
          <EmptyState
            description="暂无教学记录"
            actionLabel="刷新"
            onAction={handleRefresh}
          />
        )}

        {/* Table */}
        {(historyItems.length > 0 || isLoading) && (
          <div className="bg-white rounded-xl border border-slate-200 overflow-hidden">
            <Table<TeachingHistoryItem>
              columns={columns}
              dataSource={filteredItems}
              rowKey="session_id"
              loading={isLoading}
              onChange={handleTableChange}
              pagination={{
                current: page,
                pageSize: pageSize,
                total: total,
                showSizeChanger: true,
                pageSizeOptions: PAGE_SIZE_OPTIONS.map(String),
                showTotal: (total, range) =>
                  `第 ${range[0]}-${range[1]} 条，共 ${total} 条`,
                size: 'default',
              }}
              scroll={{ x: 800 }}
              size="middle"
            />
          </div>
        )}
      </div>

      {/* ── Detail Modal ─────────────────────────────────────────── */}
      <Modal
        title={
          <div className="flex items-center gap-2">
            <HistoryOutlined className="text-indigo-500" />
            <span>会话详情</span>
          </div>
        }
        open={modalOpen}
        onCancel={() => setModalOpen(false)}
        footer={
          <Button onClick={() => setModalOpen(false)}>关闭</Button>
        }
        width={640}
        destroyOnClose
      >
        {detailItem && (
          <div className="space-y-4">
            <Descriptions
              bordered
              size="small"
              column={1}
              labelStyle={{ width: 100, fontWeight: 500 }}
            >
              <Descriptions.Item label="会话ID">
                <Text code className="text-xs">
                  {detailItem.session_id}
                </Text>
              </Descriptions.Item>
              <Descriptions.Item label="主题">
                {detailItem.topic || detailItem.intent || '未命名'}
              </Descriptions.Item>
              <Descriptions.Item label="日期">
                <ClockCircleOutlined className="mr-1 text-slate-400" />
                {formatDate(detailItem.created_at, 'YYYY-MM-DD HH:mm')}
              </Descriptions.Item>
              <Descriptions.Item label="耗时">
                {detailItem.latency_ms
                  ? formatDuration(detailItem.latency_ms)
                  : '—'}
              </Descriptions.Item>
              <Descriptions.Item label="消息数">
                <MessageOutlined className="mr-1 text-blue-400" />
                {detailItem.message_count ?? '—'}
              </Descriptions.Item>
              <Descriptions.Item label="状态">
                {detailItem.success !== undefined ? (
                  detailItem.success ? (
                    <Tag icon={<CheckCircleOutlined />} color="success">
                      成功
                    </Tag>
                  ) : (
                    <Tag icon={<CloseCircleOutlined />} color="error">
                      失败
                    </Tag>
                  )
                ) : (
                  <Tag>未知</Tag>
                )}
              </Descriptions.Item>
            </Descriptions>

            {/* Routed Agents */}
            {detailItem.routed_agents &&
              detailItem.routed_agents.length > 0 && (
                <div>
                  <Text className="text-sm font-medium text-slate-700 block mb-2">
                    <RobotOutlined className="mr-1" />
                    参与智能体
                  </Text>
                  <div className="flex flex-wrap gap-2">
                    {detailItem.routed_agents.map((agentId) => (
                      <Tag
                        key={agentId}
                        color="indigo"
                        icon={<RobotOutlined />}
                        className="text-xs"
                      >
                        {AGENT_NAMES[agentId] || agentId}
                      </Tag>
                    ))}
                  </div>
                </div>
              )}

            {/* Token Usage */}
            {detailItem.token_usage && (
              <div>
                <Text className="text-sm font-medium text-slate-700 block mb-2">
                  <BarChartOutlined className="mr-1" />
                  Token 用量
                </Text>
                <div className="grid grid-cols-2 gap-2">
                  {Object.entries(detailItem.token_usage).map(([key, val]) => (
                    <div
                      key={key}
                      className="p-2 bg-slate-50 rounded-lg flex justify-between"
                    >
                      <Text className="text-xs text-slate-500">{key}</Text>
                      <Text className="text-xs font-medium text-slate-700">
                        {typeof val === 'number'
                          ? val.toLocaleString()
                          : String(val)}
                      </Text>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}
      </Modal>
    </div>
  );
}
