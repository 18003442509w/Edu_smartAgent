import { useState, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  Card,
  Input,
  Radio,
  List,
  Progress,
  Tag,
  Typography,
  Skeleton,
} from 'antd';
import {
  SearchOutlined,
  OrderedListOutlined,
  CalendarOutlined,
} from '@ant-design/icons';
import { searchNotes as searchNotesApi } from '@/api/notes';
import { formatDate } from '@/utils/format';
import EmptyState from '@/components/common/EmptyState';
import type { NoteSearchResult } from '@/types/education';

const { Title, Text, Paragraph } = Typography;

type SearchType = 'keyword' | 'vector' | 'graph' | 'hybrid';
type SortBy = 'relevance' | 'date';

const SEARCH_TYPE_OPTIONS: { value: SearchType; label: string; description: string }[] = [
  { value: 'keyword', label: '关键词', description: '基于关键词匹配' },
  { value: 'vector', label: '向量', description: '语义相似度搜索' },
  { value: 'graph', label: '图谱', description: '知识图谱关联搜索' },
  { value: 'hybrid', label: '混合', description: '综合多种搜索方式' },
];

const MATCH_TYPE_CONFIG: Record<string, { color: string; label: string }> = {
  keyword: { color: 'blue', label: '关键词' },
  vector: { color: 'purple', label: '向量' },
  graph: { color: 'green', label: '图谱' },
};

// Highlight matching text in a snippet
function HighlightedSnippet({
  snippet,
  highlights,
}: {
  snippet: string;
  highlights: string[];
}) {
  if (!highlights || highlights.length === 0) {
    return <Text className="text-gray-600 text-sm">{snippet}</Text>;
  }

  // Simple highlight: wrap highlighted terms in <mark>
  const allTerms = highlights.filter(Boolean);
  if (allTerms.length === 0) {
    return <Text className="text-gray-600 text-sm">{snippet}</Text>;
  }

  // Escape regex special chars and build a pattern
  const escapedTerms = allTerms.map((t) =>
    t.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'),
  );
  const pattern = new RegExp(`(${escapedTerms.join('|')})`, 'gi');
  const parts = snippet.split(pattern);

  return (
    <Text className="text-gray-600 text-sm">
      {parts.map((part, i) =>
        pattern.test(part) ? (
          <mark key={i} className="bg-yellow-200 px-0.5 rounded">
            {part}
          </mark>
        ) : (
          <span key={i}>{part}</span>
        ),
      )}
    </Text>
  );
}

export default function NoteSearch() {
  const navigate = useNavigate();

  const [searchResults, setSearchResults] = useState<NoteSearchResult[]>([]);
  const [isSearching, setIsSearching] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [query, setQuery] = useState('');
  const [searchType, setSearchType] = useState<SearchType>('hybrid');
  const [sortBy, setSortBy] = useState<SortBy>('relevance');
  const [hasSearched, setHasSearched] = useState(false);

  const handleSearch = useCallback(
    async (value: string) => {
      const trimmed = value.trim();
      if (!trimmed) return;

      setHasSearched(true);
      setIsSearching(true);
      setError(null);
      try {
        const res = await searchNotesApi(trimmed, searchType, 1, 50);
        setSearchResults(res.results);
      } catch (err: unknown) {
        const msg = err instanceof Error ? err.message : '搜索失败';
        setError(msg);
        setSearchResults([]);
      } finally {
        setIsSearching(false);
      }
    },
    [searchType],
  );

  // Sort results
  const sortedResults = [...searchResults].sort((a, b) => {
    if (sortBy === 'relevance') {
      return b.relevance_score - a.relevance_score;
    }
    return (
      new Date(b.created_at).getTime() - new Date(a.created_at).getTime()
    );
  });

  // Subject filter (client-side since search API may not support it)
  const displayResults = sortedResults;

  return (
    <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
      {/* Header */}
      <div>
        <Title level={3} className="!mb-1">
          笔记搜索
        </Title>
        <Text type="secondary">多模态智能搜索，支持关键词、语义和知识图谱检索</Text>
      </div>

      {/* Error Alert */}
      {error && (
        <div className="bg-red-50 border border-red-200 rounded-lg p-4 text-red-600">
          {error}
        </div>
      )}

      {/* Search Bar */}
      <Card className="!rounded-xl shadow-sm border-0">
        <div className="space-y-4">
          <Input.Search
            size="large"
            placeholder="搜索所有笔记..."
            enterButton={
              <span className="flex items-center gap-1">
                <SearchOutlined />
                搜索
              </span>
            }
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onSearch={handleSearch}
            loading={isSearching}
          />

          {/* Filter options */}
          <div className="flex flex-col sm:flex-row gap-4 items-start sm:items-center justify-between">
            <div>
              <Text type="secondary" className="text-xs block mb-1.5">
                搜索方式
              </Text>
              <Radio.Group
                value={searchType}
                onChange={(e) => setSearchType(e.target.value)}
                optionType="button"
                buttonStyle="solid"
                size="small"
              >
                {SEARCH_TYPE_OPTIONS.map((opt) => (
                  <Radio.Button key={opt.value} value={opt.value}>
                    {opt.label}
                  </Radio.Button>
                ))}
              </Radio.Group>
            </div>

            <div className="flex gap-3">
              {/* Sort */}
              <div>
                <Text type="secondary" className="text-xs block mb-1.5">
                  排序
                </Text>
                <Radio.Group
                  value={sortBy}
                  onChange={(e) => setSortBy(e.target.value)}
                  size="small"
                  optionType="button"
                >
                  <Radio.Button value="relevance">
                    <OrderedListOutlined className="mr-1" />
                    相关性
                  </Radio.Button>
                  <Radio.Button value="date">
                    <CalendarOutlined className="mr-1" />
                    日期
                  </Radio.Button>
                </Radio.Group>
              </div>
            </div>
          </div>
        </div>
      </Card>

      {/* Empty state before search */}
      {!hasSearched && !isSearching && searchResults.length === 0 && (
        <Card className="!rounded-xl shadow-sm border-0">
          <div className="text-center py-12">
            <SearchOutlined className="text-5xl text-gray-300 mb-4" />
            <Title level={4} className="!text-gray-400 !mb-2">
              输入关键词开始搜索
            </Title>
            <Text type="secondary">
              支持关键词、语义向量、知识图谱和混合搜索
            </Text>
          </div>
        </Card>
      )}

      {/* Loading */}
      {isSearching && (
        <Card className="!rounded-xl shadow-sm border-0">
          <div className="space-y-4">
            {[1, 2, 3, 4, 5].map((i) => (
              <Skeleton key={i} active avatar={false} paragraph={{ rows: 2 }} />
            ))}
          </div>
        </Card>
      )}

      {/* No results after search */}
      {hasSearched && !isSearching && searchResults.length === 0 && (
        <EmptyState
          description="未找到相关笔记"
          actionLabel="上传笔记"
          onAction={() => navigate('/notes/upload')}
        />
      )}

      {/* Results */}
      {hasSearched && !isSearching && searchResults.length > 0 && (
        <Card className="!rounded-xl shadow-sm border-0">
          <div className="mb-4">
            <Text type="secondary">
              找到 {searchResults.length} 条相关结果
            </Text>
          </div>
          <List
            dataSource={displayResults}
            renderItem={(item) => (
              <List.Item
                className="!px-0 hover:bg-gray-50 transition-colors rounded-lg cursor-pointer"
                onClick={() => navigate(`/notes/${item.id}`)}
              >
                <div className="w-full space-y-2">
                  {/* Title row */}
                  <div className="flex items-start justify-between gap-3">
                    <Text
                      strong
                      className="text-base text-blue-600 hover:text-blue-800 transition-colors"
                    >
                      {item.title}
                    </Text>
                    <div className="flex items-center gap-2 flex-shrink-0">
                      <Progress
                        type="circle"
                        percent={Math.round(item.relevance_score)}
                        size={40}
                        strokeColor={
                          item.relevance_score > 0.8
                            ? '#22C55E'
                            : item.relevance_score > 0.5
                              ? '#F59E0B'
                              : '#EF4444'
                        }
                        format={(percent) => `${percent}%`}
                      />
                    </div>
                  </div>

                  {/* Match type badge + date */}
                  <div className="flex items-center gap-2 flex-wrap">
                    {item.match_type && MATCH_TYPE_CONFIG[item.match_type] && (
                      <Tag color={MATCH_TYPE_CONFIG[item.match_type].color}>
                        {MATCH_TYPE_CONFIG[item.match_type].label}
                      </Tag>
                    )}
                    <Text type="secondary" className="text-xs">
                      {formatDate(item.created_at)}
                    </Text>
                  </div>

                  {/* Snippet with highlights */}
                  {item.snippet && (
                    <Paragraph
                      className="!mb-0 text-gray-600 !text-sm"
                      ellipsis={{ rows: 2 }}
                    >
                      <HighlightedSnippet
                        snippet={item.snippet}
                        highlights={item.highlights || []}
                      />
                    </Paragraph>
                  )}
                </div>
              </List.Item>
            )}
          />
        </Card>
      )}
    </div>
  );
}
