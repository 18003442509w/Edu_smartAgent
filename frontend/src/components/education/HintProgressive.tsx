import { useState, useCallback } from 'react';
import { Button, Typography } from 'antd';
import {
  InfoCircleOutlined,
  BulbOutlined,
  EyeOutlined,
  CaretDownOutlined,
  CaretRightOutlined,
} from '@ant-design/icons';
import clsx from 'clsx';

const { Text, Paragraph } = Typography;

interface HintProgressiveProps {
  hints: string[];
  visible?: boolean;
}

interface HintLevel {
  icon: React.ReactNode;
  label: string;
  bgClass: string;
  borderClass: string;
  iconColor: string;
}

const hintLevels: HintLevel[] = [
  {
    icon: <InfoCircleOutlined />,
    label: '提示',
    bgClass: 'bg-blue-50',
    borderClass: 'border-blue-200',
    iconColor: 'text-blue-500',
  },
  {
    icon: <BulbOutlined />,
    label: '详细提示',
    bgClass: 'bg-purple-50',
    borderClass: 'border-purple-200',
    iconColor: 'text-purple-500',
  },
  {
    icon: <EyeOutlined />,
    label: '接近答案',
    bgClass: 'bg-amber-50',
    borderClass: 'border-amber-200',
    iconColor: 'text-amber-500',
  },
];

export default function HintProgressive({ hints = [], visible = true }: HintProgressiveProps) {
  // Track which levels have been revealed (index-based)
  const [revealedLevels, setRevealedLevels] = useState<Set<number>>(new Set());

  const revealLevel = useCallback((levelIndex: number) => {
    setRevealedLevels((prev) => {
      const next = new Set(prev);
      next.add(levelIndex);
      return next;
    });
  }, []);

  // Allow revealing next hint only if previous was revealed
  const canReveal = (index: number) => {
    if (index === 0) return true;
    return revealedLevels.has(index - 1);
  };

  if (!visible || hints.length === 0) {
    return null;
  }

  const displayedHints = hints.slice(0, 3);

  return (
    <div className="space-y-3">
      {displayedHints.map((hint, index) => {
        const level = hintLevels[index] ?? hintLevels[2];
        const isRevealed = revealedLevels.has(index);
        const isAvailable = canReveal(index);

        return (
          <div key={index}>
            {!isRevealed ? (
              /* Collapsed state */
              <Button
                block
                onClick={() => revealLevel(index)}
                disabled={!isAvailable}
                className={clsx(
                  '!rounded-xl !h-auto !py-3 !text-left !border-dashed !flex !items-center !justify-start !gap-2',
                  level.borderClass,
                  level.bgClass,
                  'hover:!opacity-85'
                )}
              >
                <span className={clsx('text-lg', level.iconColor)}>
                  {level.icon}
                </span>
                <span className={clsx('font-medium', level.iconColor)}>
                  {isAvailable ? `显示${level.label}` : level.label}
                </span>
                {isAvailable && (
                  <CaretRightOutlined className="ml-auto text-gray-400" />
                )}
                {!isAvailable && (
                  <Text className="ml-auto text-xs text-gray-400">
                    请先查看上一条提示
                  </Text>
                )}
              </Button>
            ) : (
              /* Expanded state */
              <div
                className={clsx(
                  'rounded-xl border p-4 transition-all',
                  level.bgClass,
                  level.borderClass
                )}
              >
                <div className="flex items-center gap-2 mb-2">
                  <span className={clsx('text-lg', level.iconColor)}>
                    {level.icon}
                  </span>
                  <Text strong className={level.iconColor}>
                    {level.label}
                  </Text>
                  <CaretDownOutlined className="ml-auto text-gray-400 text-xs" />
                </div>
                <Paragraph className="!mb-0 text-gray-700 leading-relaxed text-sm">
                  {hint}
                </Paragraph>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}
