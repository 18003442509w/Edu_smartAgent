import { useState, useCallback, useEffect } from 'react';
import { Card, Progress, Button, Tag, Space, Typography } from 'antd';
import {
  LeftOutlined,
  RightOutlined,
  SwapOutlined,
  CheckCircleFilled,
  ExclamationCircleFilled,
  InboxOutlined,
} from '@ant-design/icons';
import clsx from 'clsx';
import type { FlashcardItem } from '@/types/education';

const { Text, Title } = Typography;

interface DeckProps {
  deck: {
    id: string;
    title: string;
    cards: FlashcardItem[];
  };
  onCardStatusChange?: (cardId: string, status: 'learning' | 'mastered') => void;
}

const statusConfig = {
  new: { color: 'default', label: '新卡片' },
  learning: { color: 'orange', label: '学习中' },
  mastered: { color: 'green', label: '已掌握' },
} as const;

export default function FlashcardDeck({ deck, onCardStatusChange }: DeckProps) {
  const cards = deck.cards ?? [];

  const [currentIndex, setCurrentIndex] = useState(0);
  const [isFlipped, setIsFlipped] = useState(false);
  const [cardStatuses, setCardStatuses] = useState<
    Record<string, 'new' | 'learning' | 'mastered'>
  >(() => {
    const initial: Record<string, 'new' | 'learning' | 'mastered'> = {};
    cards.forEach((c) => {
      initial[c.id] = c.status ?? 'new';
    });
    return initial;
  });

  const currentCard = cards[currentIndex] ?? null;
  const totalCards = cards.length;
  const masteredCount = Object.values(cardStatuses).filter((s) => s === 'mastered').length;
  const learningCount = Object.values(cardStatuses).filter((s) => s === 'learning').length;
  const newCount = totalCards - masteredCount - learningCount;

  // Reset flip when changing cards
  useEffect(() => {
    setIsFlipped(false);
  }, [currentIndex]);

  const goToCard = useCallback(
    (index: number) => {
      if (index < 0 || index >= totalCards) return;
      setCurrentIndex(index);
    },
    [totalCards],
  );

  const goNext = useCallback(() => {
    if (currentIndex < totalCards - 1) {
      setCurrentIndex((p) => p + 1);
    }
  }, [currentIndex, totalCards]);

  const goPrev = useCallback(() => {
    if (currentIndex > 0) {
      setCurrentIndex((p) => p - 1);
    }
  }, [currentIndex]);

  const flipCard = useCallback(() => {
    setIsFlipped((p) => !p);
  }, []);

  const setStatus = useCallback(
    (status: 'learning' | 'mastered') => {
      if (!currentCard) return;
      setCardStatuses((prev) => ({ ...prev, [currentCard.id]: status }));
      onCardStatusChange?.(currentCard.id, status);

      // Auto-advance after a short delay
      if (currentIndex < totalCards - 1) {
        setTimeout(() => setCurrentIndex((p) => p + 1), 400);
      }
    },
    [currentCard, currentIndex, totalCards, onCardStatusChange],
  );

  // Keyboard support
  useEffect(() => {
    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'ArrowLeft') {
        e.preventDefault();
        goPrev();
      } else if (e.key === 'ArrowRight') {
        e.preventDefault();
        goNext();
      } else if (e.key === ' ') {
        e.preventDefault();
        flipCard();
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [goPrev, goNext, flipCard]);

  // Empty state
  if (totalCards === 0) {
    return (
      <div className="w-full max-w-2xl mx-auto">
        <Card className="shadow-md !rounded-xl border-0 text-center py-16">
          <InboxOutlined className="text-5xl text-gray-300 mb-4" />
          <Title level={4} className="!text-gray-400 !mb-2">
            暂无卡片
          </Title>
          <Text type="secondary">该牌组还没有任何卡片</Text>
        </Card>
      </div>
    );
  }

  const progressPercent = totalCards > 0 ? Math.round((masteredCount / totalCards) * 100) : 0;

  return (
    <div className="w-full max-w-2xl mx-auto space-y-5">
      {/* Header: title + progress */}
      <Card className="shadow-sm !rounded-xl border-0" bodyStyle={{ padding: '16px 20px' }}>
        <div className="flex items-center justify-between mb-2">
          <Text strong className="text-lg text-gray-800">
            {deck.title}
          </Text>
          <Text className="text-sm text-gray-500">
            {currentIndex + 1} / {totalCards}
          </Text>
        </div>
        <Progress
          percent={progressPercent}
          strokeColor="#22C55E"
          trailColor="#E5E7EB"
          size="small"
        />
      </Card>

      {/* Flip card */}
      <div
        className="cursor-pointer perspective-[1000px] select-none"
        onClick={flipCard}
        style={{ minHeight: 260 }}
      >
        <div
          className={clsx(
            'relative w-full h-full transition-transform duration-500',
            'preserve-3d'
          )}
          style={{
            transformStyle: 'preserve-3d',
            transform: isFlipped ? 'rotateY(180deg)' : 'rotateY(0deg)',
            minHeight: 260,
          }}
        >
          {/* Front face */}
          <div
            className="absolute inset-0 rounded-2xl border border-gray-100 bg-white shadow-lg flex flex-col items-center justify-center p-8"
            style={{ backfaceVisibility: 'hidden' }}
          >
            <Text type="secondary" className="text-xs mb-4 tracking-wide uppercase">
              问题
            </Text>
            <Text className="text-xl md:text-2xl font-medium text-gray-800 text-center leading-relaxed whitespace-pre-wrap">
              {currentCard?.front ?? ''}
            </Text>
            <div className="absolute bottom-4 flex items-center gap-1 text-gray-400">
              <SwapOutlined className="text-xs" />
              <Text className="text-xs">点击翻转</Text>
            </div>
          </div>

          {/* Back face */}
          <div
            className="absolute inset-0 rounded-2xl border border-blue-100 bg-gradient-to-br from-blue-50 to-indigo-50 shadow-lg flex flex-col items-center justify-center p-8"
            style={{
              backfaceVisibility: 'hidden',
              transform: 'rotateY(180deg)',
            }}
          >
            <Text type="secondary" className="text-xs mb-4 tracking-wide uppercase">
              答案
            </Text>
            <Text className="text-xl md:text-2xl font-medium text-gray-800 text-center leading-relaxed whitespace-pre-wrap">
              {currentCard?.back ?? ''}
            </Text>
          </div>
        </div>
      </div>

      {/* Navigation arrows */}
      <div className="flex items-center justify-between">
        <Button
          shape="circle"
          icon={<LeftOutlined />}
          disabled={currentIndex === 0}
          onClick={goPrev}
          className="!shadow-sm"
          size="large"
        />
        <Space>
          <Tag color="orange" className="!rounded-full !px-3 !py-0.5">
            学习中: {learningCount}
          </Tag>
          <Tag color="green" className="!rounded-full !px-3 !py-0.5">
            已掌握: {masteredCount}
          </Tag>
          <Tag className="!rounded-full !px-3 !py-0.5">新卡片: {newCount}</Tag>
        </Space>
        <Button
          shape="circle"
          icon={<RightOutlined />}
          disabled={currentIndex >= totalCards - 1}
          onClick={goNext}
          className="!shadow-sm"
          size="large"
        />
      </div>

      {/* Status buttons */}
      <div className="flex items-center gap-3">
        <Button
          onClick={() => setStatus('learning')}
          icon={<ExclamationCircleFilled />}
          className="flex-1 !rounded-xl !h-12 !text-orange-600 !border-orange-300 hover:!border-orange-400 hover:!bg-orange-50"
          size="large"
          type="default"
        >
          仍需学习
        </Button>
        <Button
          onClick={() => setStatus('mastered')}
          icon={<CheckCircleFilled />}
          className="flex-1 !rounded-xl !h-12 !text-green-600 !border-green-300 hover:!border-green-400 hover:!bg-green-50"
          size="large"
          type="default"
        >
          已经掌握
        </Button>
      </div>

      {/* Card status info */}
      {currentCard && (
        <div className="text-center">
          <Tag color={statusConfig[cardStatuses[currentCard.id] ?? 'new'].color}>
            {statusConfig[cardStatuses[currentCard.id] ?? 'new'].label}
          </Tag>
        </div>
      )}

      {/* Keyboard hints */}
      <div className="text-center text-xs text-gray-400 space-x-4">
        <span>← → 切换卡片</span>
        <span>空格 翻转卡片</span>
      </div>
    </div>
  );
}
