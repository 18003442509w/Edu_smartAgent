import { useState, useEffect, useCallback } from 'react';
import { useSearchParams, useNavigate } from 'react-router-dom';
import {
  Card,
  Button,
  Tag,
  Typography,
  Spin,
  Alert,
  Select,
  Space,
} from 'antd';
import {
  ArrowLeftOutlined,
  CheckCircleFilled,
  ExclamationCircleFilled,
  InboxOutlined,
} from '@ant-design/icons';
import FlashcardDeckComponent from '@/components/education/FlashcardDeck';
import EmptyState from '@/components/common/EmptyState';
import { generateFlashcards, listNotes } from '@/api/notes';
import type { FlashcardDeck, NoteResponse } from '@/types/education';

const { Title, Text } = Typography;

export default function FlashcardReview() {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();
  const noteIdParam = searchParams.get('noteId');

  const [deck, setDeck] = useState<FlashcardDeck | null>(null);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // For deck selector mode (no noteId)
  const [notes, setNotes] = useState<NoteResponse[]>([]);
  const [selectedNoteId, setSelectedNoteId] = useState<number | null>(
    noteIdParam ? Number(noteIdParam) : null,
  );
  const [isLoadingNotes, setIsLoadingNotes] = useState(false);

  // Card status counts
  const [statusCounts, setStatusCounts] = useState({
    mastered: 0,
    learning: 0,
    new: 0,
  });

  // Fetch available notes for deck selector when no noteId param
  useEffect(() => {
    if (!noteIdParam) {
      setIsLoadingNotes(true);
      listNotes(1, 50)
        .then((res) => setNotes(res.items))
        .catch(() => setError('加载笔记列表失败'))
        .finally(() => setIsLoadingNotes(false));
    }
  }, [noteIdParam]);

  // Fetch/generate flashcards when a note is selected
  useEffect(() => {
    if (!selectedNoteId) return;

    setIsLoading(true);
    setError(null);

    generateFlashcards(selectedNoteId)
      .then((result) => {
        setDeck(result);
        const mastered = result.cards.filter((c) => c.status === 'mastered').length;
        const learning = result.cards.filter((c) => c.status === 'learning').length;
        const newCards = result.cards.filter(
          (c) => !c.status || c.status === 'new',
        ).length;
        setStatusCounts({ mastered, learning, new: newCards });
      })
      .catch((err: unknown) => {
        const msg = err instanceof Error ? err.message : '生成闪卡失败';
        setError(msg);
      })
      .finally(() => setIsLoading(false));
  }, [selectedNoteId]);

  const handleCardStatusChange = useCallback(
    (cardId: string, status: 'learning' | 'mastered') => {
      setStatusCounts((prev) => {
        const updated = { ...prev };
        // Decrement from old status — we track this by checking deck cards
        if (deck) {
          const card = deck.cards.find((c) => c.id === cardId);
          if (card) {
            const oldStatus = card.status || 'new';
            if (oldStatus === 'new') updated.new = Math.max(0, updated.new - 1);
            if (oldStatus === 'learning') updated.learning = Math.max(0, updated.learning - 1);
            if (oldStatus === 'mastered') updated.mastered = Math.max(0, updated.mastered - 1);
          }
        }
        if (status === 'learning') updated.learning += 1;
        if (status === 'mastered') updated.mastered += 1;
        return updated;
      });
    },
    [deck],
  );

  // Loading deck
  if (isLoading) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-10 text-center">
        <div className="flex items-center justify-center py-20"><Spin size="large" tip="正在生成闪卡..." /></div>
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
          message="生成闪卡失败"
          description={error}
          type="error"
          showIcon
          action={
            selectedNoteId && (
              <Button
                onClick={() => generateFlashcards(selectedNoteId).then(setDeck)}
              >
                重试
              </Button>
            )
          }
        />
      </div>
    );
  }

  // Deck selector mode: no note selected
  if (!selectedNoteId) {
    return (
      <div className="max-w-4xl mx-auto px-4 py-6 space-y-6">
        <div className="flex items-center gap-3">
          <Button
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate(-1)}
            type="text"
          />
          <Title level={3} className="!mb-0">闪卡复习</Title>
        </div>

        <Card className="!rounded-xl shadow-sm border-0">
          <div className="text-center py-10 space-y-4">
            <InboxOutlined className="text-5xl text-gray-300" />
            <div>
              <Title level={4} className="!text-gray-500 !mb-2">
                请先从笔记生成闪卡
              </Title>
              <Text type="secondary">
                选择一个笔记来生成对应的闪卡牌组，进行复习
              </Text>
            </div>
            <div className="max-w-md mx-auto">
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

  // Main review view with deck
  return (
    <div className="max-w-4xl mx-auto px-4 py-6 space-y-5">
      {/* Top bar */}
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div className="flex items-center gap-3">
          <Button
            icon={<ArrowLeftOutlined />}
            onClick={() => navigate(-1)}
            type="text"
          />
          <div>
            <Title level={3} className="!mb-0">{deck?.title || '闪卡复习'}</Title>
            {deck && (
              <Text type="secondary" className="text-sm">
                共 {deck.cards.length} 张卡片
              </Text>
            )}
          </div>
        </div>
        <Space wrap>
          <Tag
            color="green"
            icon={<CheckCircleFilled />}
            className="!rounded-full !px-3 !py-0.5"
          >
            已掌握: {statusCounts.mastered}
          </Tag>
          <Tag
            color="orange"
            icon={<ExclamationCircleFilled />}
            className="!rounded-full !px-3 !py-0.5"
          >
            学习中: {statusCounts.learning}
          </Tag>
          <Tag className="!rounded-full !px-3 !py-0.5">
            新卡片: {statusCounts.new}
          </Tag>
        </Space>
      </div>

      {/* Flashcard Deck */}
      {deck && deck.cards.length > 0 ? (
        <FlashcardDeckComponent
          deck={deck}
          onCardStatusChange={handleCardStatusChange}
        />
      ) : deck && deck.cards.length === 0 ? (
        <EmptyState description="该笔记暂无闪卡，AI 未能生成有效卡片" />
      ) : null}

      {/* Keyboard hints at bottom */}
      <div className="text-center text-xs text-gray-400 space-x-4 pt-4 border-t border-gray-100">
        <span>
          <Tag className="!rounded !px-1.5 !py-0 !text-xs mr-1">← →</Tag>
          切换卡片
        </span>
        <span>
          <Tag className="!rounded !px-1.5 !py-0 !text-xs mr-1">空格</Tag>
          翻转
        </span>
      </div>
    </div>
  );
}
