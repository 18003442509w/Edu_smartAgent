import { useState, useCallback } from 'react';
import {
  Select,
  Input,
  Button,
  InputNumber,
  Switch,
  Card,
  Tag,
  Alert,
  Spin,
  Typography,
  Statistic,
  Row,
  Col,
} from 'antd';
import {
  ThunderboltOutlined,
  CheckCircleOutlined,
  CloseCircleOutlined,
  TrophyOutlined,
  ExperimentOutlined,
} from '@ant-design/icons';
import { generateExercises, gradeAnswer } from '@/api/teaching';
import { SUBJECT_LIST, DIFFICULTY_LABELS } from '@/utils/constants';
import EmptyState from '@/components/common/EmptyState';
import ExerciseCard from '@/components/education/ExerciseCard';
import type { Exercise, ExerciseRequest, GradeResponse } from '@/types/agent';

const { Text, Title } = Typography;

const DIFFICULTY_OPTIONS = [
  { value: '', label: '全部' },
  { value: 'easy', label: '简单' },
  { value: 'medium', label: '中等' },
  { value: 'hard', label: '困难' },
];

// ── Grade Result Card ────────────────────────────────────────────
function GradeFeedbackCard({ feedback }: { feedback: GradeResponse | null }) {
  if (!feedback) return null;

  return (
    <div
      className={`mt-5 rounded-xl border-2 p-5 animate-slide-up ${
        feedback.is_correct
          ? 'border-green-300 bg-green-50'
          : 'border-red-300 bg-red-50'
      }`}
    >
      <div className="flex items-center gap-2 mb-2">
        {feedback.is_correct ? (
          <>
            <CheckCircleOutlined className="text-green-500 text-lg" />
            <Text strong className="text-green-600">
              回答正确！
            </Text>
          </>
        ) : (
          <>
            <CloseCircleOutlined className="text-red-500 text-lg" />
            <Text strong className="text-red-600">
              回答错误
            </Text>
          </>
        )}
        <Tag color={feedback.is_correct ? 'green' : 'red'}>
          得分: {feedback.score}%
        </Tag>
      </div>

      <Text className="text-sm text-slate-700 block whitespace-pre-wrap">
        {feedback.feedback}
      </Text>

      {feedback.error_pattern && (
        <div className="mt-2">
          <Text className="text-xs text-slate-400">错误模式: </Text>
          <Tag color="orange">{feedback.error_pattern}</Tag>
        </div>
      )}

      {feedback.improvement_hint && (
        <div className="mt-2 p-2 bg-blue-50 rounded-lg border border-blue-200">
          <Text className="text-xs font-medium text-blue-600">改进提示: </Text>
          <Text className="text-xs text-blue-700">
            {feedback.improvement_hint}
          </Text>
        </div>
      )}
    </div>
  );
}

// ── Main Page Component ──────────────────────────────────────────
export default function ExerciseCenter() {
  const [subjectId, setSubjectId] = useState<number | null>(null);
  const [topic, setTopic] = useState('');
  const [difficulty, setDifficulty] = useState('');
  const [count, setCount] = useState(5);

  const [exercises, setExercises] = useState<Exercise[]>([]);
  const [isGenerating, setIsGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [generated, setGenerated] = useState(false);

  // Practice mode
  const [practiceMode, setPracticeMode] = useState(false);
  const [currentIndex, setCurrentIndex] = useState(0);
  const [gradeResults, setGradeResults] = useState<Map<number, GradeResponse>>(
    new Map(),
  );

  // Stats
  const [stats, setStats] = useState({
    total: 0,
    answered: 0,
    correct: 0,
  });

  // Generate exercises
  const handleGenerate = useCallback(async () => {
    if (!subjectId || !topic.trim()) return;

    setIsGenerating(true);
    setError(null);
    setExercises([]);
    setGenerated(false);
    setPracticeMode(false);
    setCurrentIndex(0);
    setGradeResults(new Map());
    setStats({ total: 0, answered: 0, correct: 0 });

    try {
      const params: ExerciseRequest = {
        subject_id: subjectId,
        topic: topic.trim(),
        count,
      };
      if (difficulty) {
        params.difficulty = difficulty;
      }
      const res = await generateExercises(params);
      setExercises(res.exercises);
      setGenerated(true);
      setStats((s) => ({ ...s, total: res.exercises.length }));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '生成练习题失败';
      setError(msg);
    } finally {
      setIsGenerating(false);
    }
  }, [subjectId, topic, difficulty, count]);

  // Handle answer in practice mode
  const handleAnswered = useCallback(
    async (exerciseIdx: number, result: { correct: boolean; answer: string }) => {
      const exercise = exercises[exerciseIdx];
      if (!exercise || !subjectId) return;

      try {
        const gradeResult = await gradeAnswer({
          student_id: 0, // Will be replaced by actual auth
          subject_id: subjectId,
          exercise_id: exercise.id,
          student_answer: result.answer,
          correct_answer: exercise.correct_answer,
        });

        setGradeResults((prev) => new Map(prev).set(exerciseIdx, gradeResult));
        setStats((s) => ({
          ...s,
          answered: s.answered + 1,
          correct: s.correct + (gradeResult.is_correct ? 1 : 0),
        }));
      } catch {
        // Fallback: use local check
        const isCorrect =
          exercise.correct_answer?.trim().toLowerCase() ===
          result.answer.trim().toLowerCase();
        const localGrade: GradeResponse = {
          is_correct: isCorrect,
          score: isCorrect ? 100 : 0,
          feedback: isCorrect ? '回答正确！' : '回答错误，请再试一次。',
          error_pattern: null,
          improvement_hint: isCorrect
            ? null
            : '请仔细阅读题目，检查你的答案。',
        };
        setGradeResults((prev) => new Map(prev).set(exerciseIdx, localGrade));
        setStats((s) => ({
          ...s,
          answered: s.answered + 1,
          correct: s.correct + (isCorrect ? 1 : 0),
        }));
      }
    },
    [exercises, subjectId],
  );

  const canGenerate = subjectId !== null && topic.trim().length > 0 && !isGenerating;

  return (
    <div className="h-full overflow-y-auto">
      <div className="max-w-6xl mx-auto px-6 py-6">
        {/* Header */}
        <div className="mb-6">
          <Title level={4} className="!mb-1">
            <ExperimentOutlined className="mr-2 text-indigo-500" />
            练习中心
          </Title>
          <Text type="secondary">
            根据学科和知识点智能生成练习题，支持多种题型和难度
          </Text>
        </div>

        {/* Stats Bar */}
        {generated && (
          <div className="mb-6">
            <Row gutter={[16, 16]}>
              <Col xs={12} sm={6}>
                <Card size="small" className="text-center">
                  <Statistic
                    title="生成题目"
                    value={stats.total}
                    prefix={<ThunderboltOutlined />}
                    valueStyle={{ fontSize: 20 }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card size="small" className="text-center">
                  <Statistic
                    title="已作答"
                    value={stats.answered}
                    prefix={<ExperimentOutlined />}
                    valueStyle={{ fontSize: 20, color: '#3B82F6' }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card size="small" className="text-center">
                  <Statistic
                    title="正确数"
                    value={stats.correct}
                    prefix={<CheckCircleOutlined />}
                    valueStyle={{ fontSize: 20, color: '#22C55E' }}
                  />
                </Card>
              </Col>
              <Col xs={12} sm={6}>
                <Card size="small" className="text-center">
                  <Statistic
                    title="正确率"
                    value={
                      stats.answered > 0
                        ? Math.round((stats.correct / stats.answered) * 100)
                        : 0
                    }
                    suffix="%"
                    prefix={<TrophyOutlined />}
                    valueStyle={{
                      fontSize: 20,
                      color:
                        stats.answered > 0 && stats.correct / stats.answered >= 0.6
                          ? '#22C55E'
                          : '#F59E0B',
                    }}
                  />
                </Card>
              </Col>
            </Row>
          </div>
        )}

        {/* Filters */}
        <Card className="mb-6">
          <div className="flex flex-wrap items-end gap-3">
            <div className="flex flex-col gap-1">
              <Text className="text-xs text-slate-400">学科</Text>
              <Select
                placeholder="选择学科"
                value={subjectId}
                onChange={(v) => setSubjectId(v)}
                className="w-32"
                options={SUBJECT_LIST.map((s) => ({
                  value: s.id,
                  label: s.name,
                }))}
              />
            </div>

            <div className="flex flex-col gap-1 flex-1 min-w-[160px]">
              <Text className="text-xs text-slate-400">知识点</Text>
              <Input
                placeholder="输入知识点，如：二次函数"
                value={topic}
                onChange={(e) => setTopic(e.target.value)}
                onPressEnter={handleGenerate}
              />
            </div>

            <div className="flex flex-col gap-1">
              <Text className="text-xs text-slate-400">难度</Text>
              <Select
                value={difficulty || undefined}
                onChange={(v) => setDifficulty(v || '')}
                className="w-24"
                options={DIFFICULTY_OPTIONS}
              />
            </div>

            <div className="flex flex-col gap-1">
              <Text className="text-xs text-slate-400">数量</Text>
              <InputNumber
                min={1}
                max={20}
                value={count}
                onChange={(v) => setCount(v || 5)}
                className="w-20"
              />
            </div>

            <Button
              type="primary"
              icon={<ThunderboltOutlined />}
              onClick={handleGenerate}
              loading={isGenerating}
              disabled={!canGenerate}
              size="large"
              className="!rounded-lg"
              style={{ backgroundColor: '#4F46E5' }}
            >
              生成练习题
            </Button>

            {generated && exercises.length > 0 && (
              <div className="flex items-center gap-2 ml-auto">
                <Text className="text-sm text-slate-500">练习模式</Text>
                <Switch
                  checked={practiceMode}
                  onChange={(checked) => {
                    setPracticeMode(checked);
                    setCurrentIndex(0);
                    setGradeResults(new Map());
                    setStats((s) => ({ ...s, answered: 0, correct: 0 }));
                  }}
                />
              </div>
            )}
          </div>
        </Card>

        {/* Error Alert */}
        {error && (
          <Alert
            type="error"
            message="生成失败"
            description={error}
            showIcon
            closable
            onClose={() => setError(null)}
            className="mb-6"
          />
        )}

        {/* Loading overlay */}
        {isGenerating && (
          <div className="flex items-center justify-center py-24">
            <Spin size="large" tip="正在生成练习题...">
              <div className="p-12" />
            </Spin>
          </div>
        )}

        {/* Empty state */}
        {!generated && !isGenerating && !error && (
          <EmptyState
            description="选择学科和知识点，点击生成练习题"
            actionLabel="生成练习题"
            onAction={canGenerate ? handleGenerate : undefined}
          />
        )}

        {/* Practice Mode: one at a time */}
        {generated && practiceMode && exercises.length > 0 && (
          <div className="max-w-2xl mx-auto">
            <div className="mb-4 flex items-center justify-between">
              <Text className="text-sm font-medium text-slate-600">
                第 {currentIndex + 1} / {exercises.length} 题
              </Text>
              <div className="flex items-center gap-2">
                <Button
                  size="small"
                  disabled={currentIndex === 0}
                  onClick={() => setCurrentIndex((p) => Math.max(0, p - 1))}
                >
                  上一题
                </Button>
                <Button
                  size="small"
                  type="primary"
                  disabled={currentIndex >= exercises.length - 1}
                  onClick={() =>
                    setCurrentIndex((p) => Math.min(exercises.length - 1, p + 1))
                  }
                  className="!rounded-lg"
                >
                  下一题
                </Button>
              </div>
            </div>

            <ExerciseCard
              exercise={exercises[currentIndex]}
              onAnswered={(result) => handleAnswered(currentIndex, result)}
            />

            {gradeResults.has(currentIndex) && (
              <GradeFeedbackCard feedback={gradeResults.get(currentIndex)!} />
            )}
          </div>
        )}

        {/* Grid Mode: show all */}
        {generated && !practiceMode && exercises.length > 0 && (
          <div className="grid grid-cols-1 xl:grid-cols-2 gap-6">
            {exercises.map((exercise, idx) => (
              <ExerciseCard
                key={exercise.id || idx}
                exercise={exercise}
                onAnswered={(result) => handleAnswered(idx, result)}
              />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
