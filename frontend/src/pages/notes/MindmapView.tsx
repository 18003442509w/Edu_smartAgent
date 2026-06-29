import { useState, useEffect, useCallback, useRef } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Card,
  Button,
  Typography,
  Spin,
  Alert,
  Select,
  Space,
  message,
} from 'antd';
import {
  ExpandOutlined,
  CompressOutlined,
  DownloadOutlined,
  ArrowLeftOutlined,
  ApartmentOutlined,
} from '@ant-design/icons';
import EmptyState from '@/components/common/EmptyState';
import { getMindmap, listNotes } from '@/api/notes';
import { SUBJECT_LIST } from '@/utils/constants';
import type { MindmapNode, NoteResponse } from '@/types/education';

const { Title, Text } = Typography;

// Simple mindmap rendering component (placeholder until MindmapTree component is fully built)
function SimpleMindmapTree({
  data,
  expandedNodes,
  onToggleNode,
}: {
  data: MindmapNode;
  expandedNodes: Set<string>;
  onToggleNode: (id: string) => void;
}) {
  const renderNode = (node: MindmapNode, depth: number = 0): React.ReactNode => {
    const isExpanded = expandedNodes.has(node.id);
    const hasChildren = node.children && node.children.length > 0;
    const colors = ['#3B82F6', '#8B5CF6', '#22C55E', '#F59E0B', '#EF4444'];
    const bgColor = node.color || colors[depth % colors.length];

    return (
      <div key={node.id} className="ml-0">
        <button
          onClick={() => hasChildren && onToggleNode(node.id)}
          className={`flex items-center gap-2 px-4 py-2 rounded-lg mb-1 transition-all hover:shadow-md
            ${hasChildren ? 'cursor-pointer' : 'cursor-default'}`}
          style={{
            backgroundColor: `${bgColor}15`,
            borderLeft: `4px solid ${bgColor}`,
          }}
        >
          {hasChildren && (
            <span className="text-xs text-gray-400 w-4">
              {isExpanded ? '▼' : '▶'}
            </span>
          )}
          {!hasChildren && <span className="w-4" />}
          <Text className="text-sm font-medium">{node.label}</Text>
          {node.type && (
            <span
              className="text-xs px-1.5 py-0.5 rounded-full"
              style={{ backgroundColor: bgColor, color: '#fff' }}
            >
              {node.type === 'topic' ? '主题' : node.type === 'subtopic' ? '子题' : '细节'}
            </span>
          )}
        </button>
        {hasChildren && isExpanded && (
          <div className="ml-6 border-l-2 border-gray-200 pl-4">
            {node.children!.map((child) => renderNode(child, depth + 1))}
          </div>
        )}
      </div>
    );
  };

  return <div className="space-y-1">{renderNode(data)}</div>;
}

export default function MindmapView() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const noteIdParam = searchParams.get('noteId');

  const [mindmapData, setMindmapData] = useState<MindmapNode | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [expandedNodes, setExpandedNodes] = useState<Set<string>>(new Set());

  // For note selector mode
  const [notes, setNotes] = useState<NoteResponse[]>([]);
  const [selectedNoteId, setSelectedNoteId] = useState<number | null>(
    noteIdParam ? Number(noteIdParam) : null,
  );
  const [isLoadingNotes, setIsLoadingNotes] = useState(false);
  const [selectedSubject, setSelectedSubject] = useState<number | undefined>(undefined);

  const containerRef = useRef<HTMLDivElement>(null);

  // Load notes for selector
  useEffect(() => {
    if (!noteIdParam) {
      setIsLoadingNotes(true);
      listNotes(1, 100, selectedSubject)
        .then((res) => setNotes(res.items))
        .catch(() => setError('加载笔记列表失败'))
        .finally(() => setIsLoadingNotes(false));
    }
  }, [noteIdParam, selectedSubject]);

  // Fetch mindmap data when note is selected
  useEffect(() => {
    if (!selectedNoteId) return;

    setIsLoading(true);
    setError(null);

    getMindmap(selectedNoteId)
      .then((data) => {
        setMindmapData(data);
        // Auto-expand first level
        const firstLevel = new Set<string>();
        firstLevel.add(data.id);
        if (data.children) {
          data.children.forEach((c) => firstLevel.add(c.id));
        }
        setExpandedNodes(firstLevel);
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : '加载思维导图失败';
        setError(msg);
      })
      .finally(() => setIsLoading(false));
  }, [selectedNoteId]);

  const handleToggleNode = useCallback((id: string) => {
    setExpandedNodes((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }, []);

  const handleExpandAll = useCallback(() => {
    if (!mindmapData) return;
    const allIds = new Set<string>();
    const collectIds = (node: MindmapNode) => {
      allIds.add(node.id);
      if (node.children) {
        node.children.forEach(collectIds);
      }
    };
    collectIds(mindmapData);
    setExpandedNodes(allIds);
  }, [mindmapData]);

  const handleCollapseAll = useCallback(() => {
    if (!mindmapData) return;
    const rootOnly = new Set<string>();
    rootOnly.add(mindmapData.id);
    setExpandedNodes(rootOnly);
  }, [mindmapData]);

  const handleExportPNG = useCallback(async () => {
    if (!containerRef.current) return;

    try {
      // Use html-to-image or similar; for now show a message
      message.info('正在准备导出图片...');

      const { toPng } = await import('html-to-image');
      const dataUrl = await toPng(containerRef.current, {
        backgroundColor: '#ffffff',
        pixelRatio: 2,
      });

      const link = document.createElement('a');
      link.download = `mindmap-${selectedNoteId || 'export'}.png`;
      link.href = dataUrl;
      link.click();
      message.success('思维导图已导出');
    } catch {
      // Fallback: try html2canvas
      try {
        const html2canvas = (await import('html2canvas')).default;
        const canvas = await html2canvas(containerRef.current, {
          backgroundColor: '#ffffff',
          scale: 2,
        });
        const link = document.createElement('a');
        link.download = `mindmap-${selectedNoteId || 'export'}.png`;
        link.href = canvas.toDataURL('image/png');
        link.click();
        message.success('思维导图已导出');
      } catch {
        message.warning('导出功能需要安装 html-to-image 或 html2canvas 库');
      }
    }
  }, [selectedNoteId]);

  // Loading
  if (isLoading) {
    return (
      <div className="h-screen flex items-center justify-center">
        <div className="flex items-center justify-center py-20"><Spin size="large" tip="正在生成思维导图..." /></div>
      </div>
    );
  }

  // Error
  if (error) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-6 space-y-4">
        <button
          onClick={() => navigate(-1)}
          className="flex items-center gap-1 text-gray-500 hover:text-blue-500 transition-colors text-sm"
        >
          <ArrowLeftOutlined />
          返回
        </button>
        <Alert
          message="加载思维导图失败"
          description={error}
          type="error"
          showIcon
          action={
            selectedNoteId && (
              <Button onClick={() => getMindmap(selectedNoteId).then(setMindmapData)}>
                重试
              </Button>
            )
          }
        />
      </div>
    );
  }

  // No note selected — show selector
  if (!selectedNoteId) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
        <div className="flex items-center gap-3">
          <Button
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate(-1)}
            type="text"
          />
          <Title level={3} className="!mb-0">思维导图</Title>
        </div>

        <Card className="!rounded-xl shadow-sm border-0">
          <div className="text-center py-10 space-y-4">
            <ApartmentOutlined className="text-5xl text-gray-300" />
            <div>
              <Title level={4} className="!text-gray-500 !mb-2">
                选择笔记生成思维导图
              </Title>
              <Text type="secondary">
                选择一个笔记，AI 将自动生成结构化的思维导图
              </Text>
            </div>
            <div className="max-w-xl mx-auto space-y-3">
              <Select
                size="large"
                placeholder="选择学科筛选（可选）"
                className="w-full"
                allowClear
                value={selectedSubject}
                onChange={(value) => setSelectedSubject(value)}
                options={SUBJECT_LIST.map((s) => ({
                  value: s.id,
                  label: s.name,
                }))}
              />
              <Select
                size="large"
                placeholder="选择笔记..."
                className="w-full"
                loading={isLoadingNotes}
                showSearch
                filterOption={(input, option) =>
                  (option?.label as string)?.toLowerCase().includes(input.toLowerCase())
                }
                value={null}
                onChange={(value: number) => setSelectedNoteId(value)}
                options={notes.map((n) => ({
                  value: n.id,
                  label: `${n.title}${n.subject_name ? ` (${n.subject_name})` : ''}`,
                }))}
              />
            </div>
          </div>
        </Card>
      </div>
    );
  }

  // Main mindmap view
  return (
    <div className="h-screen flex flex-col">
      {/* Toolbar */}
      <div className="flex items-center justify-between px-6 py-3 bg-white border-b border-gray-200 shadow-sm flex-shrink-0">
        <div className="flex items-center gap-3">
          <Button
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate(`/notes/${selectedNoteId}`)}
            type="text"
          >
            返回笔记
          </Button>
          {mindmapData && (
            <Text strong className="text-lg truncate max-w-md">
              {mindmapData.label}
            </Text>
          )}
        </div>
        <Space>
          <Button
            icon={<ExpandOutlined />}
            onClick={handleExpandAll}
          >
            展开全部
          </Button>
          <Button
            icon={<CompressOutlined />}
            onClick={handleCollapseAll}
          >
            折叠全部
          </Button>
          <Button
            icon={<DownloadOutlined />}
            onClick={handleExportPNG}
            type="primary"
          >
            导出PNG
          </Button>
        </Space>
      </div>

      {/* Mindmap content area */}
      <div
        ref={containerRef}
        className="flex-1 overflow-auto p-8 bg-gradient-to-br from-gray-50 to-blue-50"
      >
        {mindmapData ? (
          <div className="max-w-4xl mx-auto">
            <SimpleMindmapTree
              data={mindmapData}
              expandedNodes={expandedNodes}
              onToggleNode={handleToggleNode}
            />
          </div>
        ) : (
          <EmptyState description="暂无思维导图数据" />
        )}
      </div>
    </div>
  );
}
