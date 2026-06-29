import { useState, useMemo } from 'react';
import { Card, Tag, Radio, Input, Button, Space, Typography } from 'antd';
import {
  CheckCircleFilled,
  CloseCircleFilled,
} from '@ant-design/icons';
import clsx from 'clsx';
import { DIFFICULTY_LABELS, DIFFICULTY_COLORS } from '@/utils/constants';

const { Text, Paragraph } = Typography;
const { TextArea } = Input;

export interface ExerciseData {
  id?: string | number;
  question: string;
  question_type: 'multiple_choice' | 'fill_blank' | 'short_answer' | 'essay';
  options?: string[];
  correct_answer?: string;
  explanation?: string;
  topic_tag?: string;
  difficulty?: 'easy' | 'medium' | 'hard';
}

interface ExerciseCardProps {
  exercise: ExerciseData;
  onAnswered?: (result: { correct: boolean; answer: string }) => void;
}

const difficultyTagColors: Record<string, string> = {
  easy: 'green',
  medium: 'gold',
  hard: 'red',
};

export default function ExerciseCard({ exercise, onAnswered }: ExerciseCardProps) {
  const [userAnswer, setUserAnswer] = useState<string>('');
  const [submitted, setSubmitted] = useState(false);
  const [showExplanation, setShowExplanation] = useState(false);

  const isCorrect = useMemo(() => {
    if (!submitted || !exercise.correct_answer) return null;
    const correct = exercise.correct_answer.trim().toLowerCase();
    const given = userAnswer.trim().toLowerCase();
    return correct === given;
  }, [submitted, userAnswer, exercise.correct_answer]);

  const canSubmit = userAnswer.trim().length > 0 && !submitted;

  const handleSubmit = () => {
    if (!canSubmit) return;
    setSubmitted(true);
    onAnswered?.({
      correct: isCorrect ?? false,
      answer: userAnswer.trim(),
    });
  };

  const handleReset = () => {
    setUserAnswer('');
    setSubmitted(false);
    setShowExplanation(false);
  };

  const renderAnswerInput = () => {
    switch (exercise.question_type) {
      case 'multiple_choice':
        return (
          <Radio.Group
            onChange={(e) => setUserAnswer(e.target.value)}
            value={userAnswer}
            disabled={submitted}
            className="w-full"
          >
            <Space direction="vertical" className="w-full">
              {(exercise.options ?? []).map((opt, idx) => (
                <Radio
                  key={idx}
                  value={opt}
                  className={clsx(
                    'w-full rounded-lg border px-4 py-2.5 transition-colors',
                    {
                      'border-green-400 bg-green-50':
                        submitted && exercise.correct_answer?.trim().toLowerCase() === opt.trim().toLowerCase(),
                      'border-red-400 bg-red-50':
                        submitted &&
                        userAnswer === opt &&
                        exercise.correct_answer?.trim().toLowerCase() !== opt.trim().toLowerCase(),
                      'border-gray-200 hover:border-blue-300': !submitted,
                    }
                  )}
                >
                  <span className="text-sm">{opt}</span>
                </Radio>
              ))}
            </Space>
          </Radio.Group>
        );

      case 'fill_blank':
      case 'short_answer':
        return (
          <Input
            placeholder={exercise.question_type === 'fill_blank' ? '请输入答案...' : '请输入简短答案...'}
            value={userAnswer}
            onChange={(e) => setUserAnswer(e.target.value)}
            disabled={submitted}
            size="large"
            className={clsx('mt-2', {
              'border-green-400': submitted && isCorrect,
              'border-red-400': submitted && !isCorrect,
            })}
            onPressEnter={handleSubmit}
          />
        );

      case 'essay':
        return (
          <TextArea
            placeholder="请输入你的回答..."
            value={userAnswer}
            onChange={(e) => setUserAnswer(e.target.value)}
            disabled={submitted}
            rows={4}
            className="mt-2"
          />
        );

      default:
        return (
          <Input
            placeholder="请输入答案..."
            value={userAnswer}
            onChange={(e) => setUserAnswer(e.target.value)}
            disabled={submitted}
            size="large"
          />
        );
    }
  };

  return (
    <Card
      className="w-full max-w-2xl mx-auto shadow-md !rounded-xl border-0"
      bodyStyle={{ padding: '24px' }}
    >
      {/* Header: difficulty badge + topic tag */}
      <div className="flex items-center gap-2 mb-4 flex-wrap">
        {exercise.difficulty && (
          <Tag color={difficultyTagColors[exercise.difficulty]}>
            {DIFFICULTY_LABELS[exercise.difficulty] ?? exercise.difficulty}
          </Tag>
        )}
        {exercise.topic_tag && (
          <Tag color="blue" className="!rounded-full">
            {exercise.topic_tag}
          </Tag>
        )}
      </div>

      {/* Question */}
      <div className="mb-5">
        <Text className="text-base font-medium text-gray-800 leading-relaxed whitespace-pre-wrap">
          {exercise.question}
        </Text>
      </div>

      {/* Answer input area */}
      {renderAnswerInput()}

      {/* Action buttons */}
      <div className="mt-5 flex items-center gap-3">
        {!submitted ? (
          <Button
            type="primary"
            onClick={handleSubmit}
            disabled={!canSubmit}
            className="!rounded-lg"
          >
            提交答案
          </Button>
        ) : (
          <Button onClick={handleReset} className="!rounded-lg">
            重新作答
          </Button>
        )}
      </div>

      {/* Result overlay */}
      {submitted && (
        <div
          className={clsx(
            'mt-5 rounded-xl border-2 p-5 transition-all',
            isCorrect
              ? 'border-green-300 bg-green-50'
              : 'border-red-300 bg-red-50'
          )}
        >
          <div className="flex items-center gap-2 mb-2">
            {isCorrect ? (
              <>
                <CheckCircleFilled className="text-green-500 text-lg" />
                <Text strong className="text-green-600">
                  回答正确！
                </Text>
              </>
            ) : (
              <>
                <CloseCircleFilled className="text-red-500 text-lg" />
                <Text strong className="text-red-600">
                  回答错误
                </Text>
              </>
            )}
          </div>

          {/* Correct answer */}
          {exercise.correct_answer && (
            <div className="mt-2">
              <Text type="secondary" className="text-xs">
                正确答案：
              </Text>
              <Paragraph className="mt-1 mb-0 font-medium text-gray-800">
                {exercise.correct_answer}
              </Paragraph>
            </div>
          )}

          {/* Explanation toggle */}
          {exercise.explanation && (
            <div className="mt-3">
              {!showExplanation ? (
                <Button
                  type="link"
                  onClick={() => setShowExplanation(true)}
                  className="!p-0 !h-auto text-blue-500"
                >
                  查看解析
                </Button>
              ) : (
                <div className="bg-white rounded-lg p-3 mt-1">
                  <Text type="secondary" className="text-xs">
                    解析：
                  </Text>
                  <Paragraph className="mt-1 mb-0 text-gray-700 leading-relaxed whitespace-pre-wrap">
                    {exercise.explanation}
                  </Paragraph>
                </div>
              )}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
