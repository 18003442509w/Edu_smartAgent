import { useEffect, useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Card,
  Input,
  Select,
  Pagination,
  Tag,
  Skeleton,
  Typography,
  Space,
  Row,
  Col,
} from 'antd';
import {
  SearchOutlined,
  PlusOutlined,
  FileTextOutlined,
} from '@ant-design/icons';
import { useNotesStore } from '@/stores/notesStore';
import { SUBJECT_LIST, DIFFICULTY_LABELS, DIFFICULTY_COLORS } from '@/utils/constants';
import { formatDate } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';

const { Text, Title } = Typography;

type SortType = 'newest' | 'oldest' | 'difficulty';

export default function NoteBrowse() {
  const navigate = useNavigate();
  const { notes, totalNotes, isLoading, error, fetchNotes } = useNotesStore();

  const [searchText, setSearchText] = useState('');
  const [selectedSubject, setSelectedSubject] = useState<number | undefined>(undefined);
  const [sortType, setSortType] = useState<SortType>('newest');
  const [currentPage, setCurrentPage] = useState(1);
  const pageSize = 12;

  const loadNotes = useCallback(() => {
    fetchNotes({
      page: currentPage,
      pageSize,
      subjectId: selectedSubject,
      search: searchText || undefined,
    });
  }, [fetchNotes, currentPage, pageSize, selectedSubject, searchText]);

  useEffect(() => {
    loadNotes();
  }, [loadNotes]);

  const handleSearch = (value: string) => {
    setSearchText(value);
    setCurrentPage(1);
  };

  const handleSubjectChange = (value: number | undefined) => {
    setSelectedSubject(value);
    setCurrentPage(1);
  };

  const handlePageChange = (page: number) => {
    setCurrentPage(page);
  };

  // Sort notes locally (client-side sort since we fetch all from the same endpoint)
  const sortedNotes = [...notes].sort((a, b) => {
    if (sortType === 'newest') {
      return new Date(b.created_at).getTime() - new Date(a.created_at).getTime();
    }
    if (sortType === 'oldest') {
      return new Date(a.created_at).getTime() - new Date(b.created_at).getTime();
    }
    // sort by difficulty
    const diffOrder: Record<string, number> = { hard: 3, medium: 2, easy: 1 };
    const aDiff = diffOrder[a.difficulty ?? ''] ?? 0;
    const bDiff = diffOrder[b.difficulty ?? ''] ?? 0;
    return bDiff - aDiff;
  });

  const subjectOptions = [
    { value: undefined, label: '全部学科' },
    ...SUBJECT_LIST.map((s) => ({ value: s.id as number | undefined, label: s.name })),
  ];

  const sortOptions: { value: SortType; label: string }[] = [
    { value: 'newest', label: '最新' },
    { value: 'oldest', label: '最旧' },
    { value: 'difficulty', label: '按难度' },
  ];

  // Loading state
  if (isLoading && notes.length === 0) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-6 space-y-6">
        <div className="flex items-center justify-between">
          <Title level={3} className="!mb-0">笔记文库</Title>
        </div>
        <Input.Search
          placeholder="搜索笔记..."
          prefix={<SearchOutlined />}
          size="large"
          disabled
        />
        <div className="flex gap-4">
          <Skeleton.Input active style={{ width: 160 }} />
          <Skeleton.Input active style={{ width: 120 }} />
        </div>
        <Row gutter={[16, 16]}>
          {[1, 2, 3, 4, 5, 6].map((i) => (
            <Col xs={24} sm={12} lg={8} key={i}>
              <Card className="!rounded-xl shadow-sm border-0">
                <Skeleton active paragraph={{ rows: 3 }} title />
              </Card>
            </Col>
          ))}
        </Row>
      </div>
    );
  }

  // Empty state
  if (!isLoading && notes.length === 0 && !error) {
    return (
      <div className="max-w-7xl mx-auto px-4 py-6">
        <div className="flex items-center justify-between mb-6">
          <Title level={3} className="!mb-0">笔记文库</Title>
        </div>
        <div className="mb-6">
          <Input.Search
            placeholder="搜索笔记..."
            prefix={<SearchOutlined />}
            size="large"
            onSearch={handleSearch}
            allowClear
          />
        </div>
        <EmptyState
          description="还没有笔记，去上传第一篇吧"
          actionLabel="上传笔记"
          onAction={() => navigate('/notes/upload')}
        />
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto px-4 py-6 space-y-6">
      {/* Header */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <Title level={3} className="!mb-1">笔记文库</Title>
          <Text type="secondary">共 {totalNotes} 篇笔记</Text>
        </div>
        <button
          onClick={() => navigate('/notes/upload')}
          className="px-4 py-2 bg-blue-500 text-white rounded-lg hover:bg-blue-600 transition-colors flex items-center gap-2 text-sm font-medium"
        >
          <PlusOutlined />
          上传笔记
        </button>
      </div>

      {/* Search & Filters */}
      <div className="flex flex-col sm:flex-row gap-4">
        <Input.Search
          placeholder="搜索笔记..."
          prefix={<SearchOutlined />}
          size="large"
          onSearch={handleSearch}
          allowClear
          className="flex-1"
          defaultValue={searchText}
        />
        <Select
          size="large"
          value={selectedSubject}
          onChange={handleSubjectChange}
          className="w-full sm:w-40"
          options={subjectOptions}
        />
        <Select
          size="large"
          value={sortType}
          onChange={(value: SortType) => setSortType(value)}
          className="w-full sm:w-32"
          options={sortOptions}
        />
      </div>

      {/* Error Alert */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-600">
          {error}
        </div>
      )}

      {/* Notes Grid */}
      <Row gutter={[16, 16]}>
        {sortedNotes.map((note) => (
          <Col xs={24} sm={12} lg={8} key={note.id}>
            <Card
              hoverable
              className="!rounded-xl shadow-sm border-0 h-full cursor-pointer transition-shadow hover:shadow-md"
              onClick={() => navigate(`/notes/${note.id}`)}
            >
              <div className="space-y-3">
                {/* Title */}
                <Text strong className="text-base block line-clamp-2" style={{ minHeight: 48 }}>
                  {note.title}
                </Text>

                {/* Tags row */}
                <div className="flex flex-wrap gap-2">
                  {note.subject_name && (
                    <Tag color="blue">{note.subject_name}</Tag>
                  )}
                  {note.difficulty && (
                    <Tag color={DIFFICULTY_COLORS[note.difficulty] || 'default'}>
                      {DIFFICULTY_LABELS[note.difficulty] || note.difficulty}
                    </Tag>
                  )}
                </div>

                {/* Info row */}
                <div className="flex items-center justify-between text-xs text-gray-500">
                  <Space size={4}>
                    <FileTextOutlined />
                    <span>
                      {note.content?.knowledge_points?.length ?? 0} 个知识点
                    </span>
                  </Space>
                  <span>{formatDate(note.created_at)}</span>
                </div>

                {/* Flashcards count if available */}
                {note.flashcards_count != null && note.flashcards_count > 0 && (
                  <div className="text-xs text-blue-500">
                    {note.flashcards_count} 张闪卡
                  </div>
                )}
              </div>
            </Card>
          </Col>
        ))}
      </Row>

      {/* Pagination */}
      {totalNotes > pageSize && (
        <div className="flex justify-center pt-4">
          <Pagination
            current={currentPage}
            pageSize={pageSize}
            total={totalNotes}
            onChange={handlePageChange}
            showSizeChanger={false}
            showTotal={(total) => `共 ${total} 篇笔记`}
          />
        </div>
      )}
    </div>
  );
}
