import { useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  Card,
  Tag,
  Button,
  Popconfirm,
  Typography,
  Space,
  Alert,
} from 'antd';
import {
  EditOutlined,
  DeleteOutlined,
  ThunderboltOutlined,
  ApartmentOutlined,
  ArrowLeftOutlined,
  ClockCircleOutlined,
  BulbOutlined,
} from '@ant-design/icons';
import { useNotesStore } from '@/stores/notesStore';
import { DIFFICULTY_LABELS, DIFFICULTY_COLORS } from '@/utils/constants';
import { formatDate } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import type { NoteResponse } from '@/types/education';

// Placeholder for StructuredNote component — will render the note content
function StructuredNoteDisplay({ note }: { note: NoteResponse }) {
  const content = note.content;
  return (
    <div className="space-y-6">
      {/* Knowledge Points */}
      {content.knowledge_points.length > 0 && (
        <div>
          <Typography.Title level={4} className="!mb-3 flex items-center gap-2">
            <BulbOutlined className="text-yellow-500" />
            知识点 ({content.knowledge_points.length})
          </Typography.Title>
          <div className="space-y-3">
            {content.knowledge_points.map((kp) => (
              <Card key={kp.id} className="!rounded-lg shadow-sm border-0 bg-gray-50" size="small">
                <Typography.Text strong className="block mb-1">{kp.title}</Typography.Text>
                <Typography.Paragraph className="!mb-1 text-gray-600" style={{ marginBottom: 0 }}>
                  {kp.content}
                </Typography.Paragraph>
                {kp.confidence_level != null && (
                  <div className="mt-2">
                    <Tag color={kp.confidence_level > 0.7 ? 'green' : kp.confidence_level > 0.4 ? 'orange' : 'red'}>
                      置信度: {Math.round(kp.confidence_level * 100)}%
                    </Tag>
                  </div>
                )}
                {kp.related_concepts && kp.related_concepts.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1">
                    {kp.related_concepts.map((concept) => (
                      <Tag key={concept} color="geekblue">{concept}</Tag>
                    ))}
                  </div>
                )}
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Difficulties */}
      {content.difficulties.length > 0 && (
        <div>
          <Typography.Title level={4} className="!mb-3">
            难点解析 ({content.difficulties.length})
          </Typography.Title>
          <div className="space-y-3">
            {content.difficulties.map((d) => (
              <Card key={d.id} className="!rounded-lg shadow-sm border-0" size="small">
                <div className="flex items-center gap-2 mb-1">
                  <Typography.Text strong>{d.description}</Typography.Text>
                  {d.severity && (
                    <Tag color={d.severity === 'high' ? 'red' : d.severity === 'medium' ? 'orange' : 'green'}>
                      {d.severity === 'high' ? '高' : d.severity === 'medium' ? '中' : '低'}
                    </Tag>
                  )}
                </div>
                {d.resolution && (
                  <Typography.Paragraph className="!mb-0 text-gray-600">
                    解决方法: {d.resolution}
                  </Typography.Paragraph>
                )}
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Exercises */}
      {content.exercises.length > 0 && (
        <div>
          <Typography.Title level={4} className="!mb-3">
            配套练习 ({content.exercises.length})
          </Typography.Title>
          <div className="space-y-3">
            {content.exercises.map((ex, idx) => (
              <Card key={ex.id} className="!rounded-lg shadow-sm border-0" size="small">
                <Typography.Text strong>
                  {idx + 1}. {ex.question}
                </Typography.Text>
                <div className="mt-2 p-3 bg-blue-50 rounded-lg">
                  <Typography.Text className="text-gray-700">{ex.answer}</Typography.Text>
                </div>
                <div className="mt-2 flex gap-2">
                  {ex.type && <Tag>{ex.type}</Tag>}
                  {ex.difficulty && (
                    <Tag color={DIFFICULTY_COLORS[ex.difficulty] || 'default'}>
                      {DIFFICULTY_LABELS[ex.difficulty] || ex.difficulty}
                    </Tag>
                  )}
                </div>
              </Card>
            ))}
          </div>
        </div>
      )}

      {/* Summary */}
      {note.summary && (
        <div>
          <Typography.Title level={4} className="!mb-3">摘要</Typography.Title>
          <Card className="!rounded-lg shadow-sm border-0 bg-gray-50" size="small">
            <Typography.Paragraph className="!mb-0 text-gray-700">{note.summary}</Typography.Paragraph>
          </Card>
        </div>
      )}
    </div>
  );
}

// Mock related notes for sidebar
function getMockRelatedNotes(currentNoteId: number): { id: number; title: string }[] {
  const mockTitles = [
    '三角函数基础知识点',
    '二次函数图像与性质',
    '圆的方程与几何应用',
  ];
  return mockTitles.map((title, i) => ({
    id: currentNoteId + i + 1,
    title,
  }));
}

export default function NoteDetail() {
  const { noteId } = useParams<{ noteId: string }>();
  const navigate = useNavigate();
  const { currentNote, isLoading, error, fetchNote, deleteNote } = useNotesStore();

  useEffect(() => {
    if (noteId) {
      fetchNote(Number(noteId));
    }
  }, [noteId, fetchNote]);

  const handleDelete = async () => {
    if (noteId) {
      await deleteNote(Number(noteId));
      navigate('/notes/browse');
    }
  };

  // Loading state
  if (isLoading) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-6">
        <LoadingSkeleton rows={8} avatar={false} />
      </div>
    );
  }

  // Error state
  if (error) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-6">
        <Alert
          message="加载失败"
          description={error}
          type="error"
          showIcon
          action={
            <Button onClick={() => noteId && fetchNote(Number(noteId))}>
              重试
            </Button>
          }
        />
      </div>
    );
  }

  // Not found state
  if (!currentNote) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-6">
        <EmptyState
          description="笔记未找到"
          actionLabel="返回文库"
          onAction={() => navigate('/notes/browse')}
        />
      </div>
    );
  }

  const relatedNotes = getMockRelatedNotes(currentNote.id);

  return (
    <div className="max-w-7xl mx-auto px-4 py-6">
      {/* Back button */}
      <button
        onClick={() => navigate('/notes/browse')}
        className="flex items-center gap-1 text-gray-500 hover:text-blue-500 transition-colors mb-4 text-sm"
      >
        <ArrowLeftOutlined />
        返回文库
      </button>

      <div className="flex flex-col lg:flex-row gap-6">
        {/* Main content */}
        <div className="flex-1 min-w-0">
          {/* Top Info Card */}
          <Card className="!rounded-xl shadow-sm border-0 mb-6">
            <div className="space-y-3">
              <div className="flex items-start justify-between flex-wrap gap-3">
                <Typography.Title level={3} className="!mb-0">
                  {currentNote.title}
                </Typography.Title>
                <Space wrap>
                  <Button
                    icon={<EditOutlined />}
                    onClick={() => navigate(`/notes/upload`)}
                  >
                    编辑
                  </Button>
                  <Popconfirm
                    title="确认删除"
                    description="删除后笔记将无法恢复，确定要删除吗？"
                    onConfirm={handleDelete}
                    okText="确认删除"
                    cancelText="取消"
                    okButtonProps={{ danger: true }}
                  >
                    <Button danger icon={<DeleteOutlined />}>
                      删除
                    </Button>
                  </Popconfirm>
                </Space>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {currentNote.subject_name && (
                  <Tag color="blue">{currentNote.subject_name}</Tag>
                )}
                {currentNote.difficulty && (
                  <Tag color={DIFFICULTY_COLORS[currentNote.difficulty] || 'default'}>
                    {DIFFICULTY_LABELS[currentNote.difficulty] || currentNote.difficulty}
                  </Tag>
                )}
                <span className="flex items-center gap-1 text-sm text-gray-400">
                  <ClockCircleOutlined />
                  {formatDate(currentNote.created_at, 'YYYY-MM-DD HH:mm')}
                </span>
              </div>

              {/* Quick action buttons */}
              <div className="flex flex-wrap gap-2 pt-2">
                <Button
                  type="primary"
                  icon={<ThunderboltOutlined />}
                  onClick={() => navigate(`/notes/flashcards?noteId=${currentNote.id}`)}
                >
                  生成闪卡
                </Button>
                <Button
                  icon={<ApartmentOutlined />}
                  onClick={() => navigate(`/notes/mindmap?noteId=${currentNote.id}`)}
                >
                  查看思维导图
                </Button>
              </div>
            </div>
          </Card>

          {/* Structured Content */}
          <Card className="!rounded-xl shadow-sm border-0" title="笔记内容">
            <StructuredNoteDisplay note={currentNote} />
          </Card>
        </div>

        {/* Right sidebar */}
        <div className="hidden lg:block w-80 flex-shrink-0 space-y-4">
          {/* Related Notes */}
          <Card className="!rounded-xl shadow-sm border-0" title="相关笔记">
            <div className="space-y-2">
              {relatedNotes.map((rn) => (
                <button
                  key={rn.id}
                  onClick={() => navigate(`/notes/${rn.id}`)}
                  className="w-full text-left p-3 rounded-lg hover:bg-gray-50 transition-colors block border border-gray-100"
                >
                  <Typography.Text className="text-sm line-clamp-2">
                    {rn.title}
                  </Typography.Text>
                </button>
              ))}
            </div>
          </Card>

          {/* Quick Actions */}
          <Card className="!rounded-xl shadow-sm border-0" title="快捷操作">
            <div className="space-y-2">
              <Button
                block
                type="primary"
                icon={<ThunderboltOutlined />}
                onClick={() => navigate(`/notes/flashcards?noteId=${currentNote.id}`)}
              >
                生成闪卡
              </Button>
              <Button
                block
                icon={<ApartmentOutlined />}
                onClick={() => navigate(`/notes/mindmap?noteId=${currentNote.id}`)}
              >
                思维导图
              </Button>
            </div>
          </Card>
        </div>
      </div>
    </div>
  );
}
