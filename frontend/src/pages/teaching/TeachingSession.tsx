import { useState, useRef, useEffect, useCallback } from 'react';
import {
  Input,
  Button,
  Select,
  Tag,
  Avatar,
  Tooltip,
  Alert,
  Typography,
  Divider,
} from 'antd';
import {
  SendOutlined,
  RobotOutlined,
  UserOutlined,
  BookOutlined,
  ClockCircleOutlined,
  MessageOutlined,
  ClearOutlined,
} from '@ant-design/icons';
import { useTeachingStore } from '@/stores/teachingStore';
import { SUBJECT_LIST, AGENT_NAMES, PHASE_LABELS } from '@/utils/constants';
import { formatDuration } from '@/utils/format';
import AgentThinking from '@/components/agent/AgentThinking';
import OrchestratorIndicator from '@/components/agent/OrchestratorIndicator';
import StatusBadge from '@/components/common/StatusBadge';
import EmptyState from '@/components/common/EmptyState';
import LoadingSkeleton from '@/components/common/LoadingSkeleton';
import ExerciseCard from '@/components/education/ExerciseCard';
import type { AgentMessage, Exercise } from '@/types/agent';

const { Text, Title } = Typography;
const { TextArea } = Input;

// ── Inline HintProgressive UI ────────────────────────────────────
function HintProgressive({
  hints,
  visible,
}: {
  hints: string[];
  visible: boolean;
}) {
  const [currentHint, setCurrentHint] = useState(0);
  if (!visible || !hints.length) return null;
  return (
    <div className="mt-3 p-3 bg-blue-50 rounded-lg border border-blue-200 animate-slide-up">
      <div className="flex items-center justify-between mb-2">
        <span className="text-xs font-medium text-blue-600">
          提示 ({currentHint + 1}/{hints.length})
        </span>
      </div>
      <p className="text-sm text-blue-800">{hints[currentHint]}</p>
      {currentHint < hints.length - 1 && (
        <Button
          size="small"
          type="link"
          className="mt-1 p-0 text-blue-500"
          onClick={() => setCurrentHint((p) => p + 1)}
        >
          更多提示
        </Button>
      )}
    </div>
  );
}

// ── Agent Message Bubble ─────────────────────────────────────────
function MessageBubble({
  message,
  isLast,
}: {
  message: AgentMessage;
  isLast: boolean;
}) {
  const isUser = message.role === 'user';

  if (isUser) {
    return (
      <div className="flex justify-end mb-4 animate-slide-up">
        <div className="max-w-[70%]">
          <div className="bg-primary-500 text-white rounded-2xl rounded-br-md px-4 py-3 shadow-sm"
            style={{ backgroundColor: '#4F46E5' }}>
            <p className="text-sm leading-relaxed whitespace-pre-wrap break-words">
              {message.content}
            </p>
          </div>
        </div>
        <Avatar
          icon={<UserOutlined />}
          className="ml-2 flex-shrink-0"
          style={{ backgroundColor: '#4F46E5' }}
          size={32}
        />
      </div>
    );
  }

  return (
    <div className="flex mb-4 animate-slide-up">
      <Avatar
        icon={<RobotOutlined />}
        className="mr-2 flex-shrink-0"
        style={{ backgroundColor: '#22C55E' }}
        size={32}
      />
      <div className="max-w-[75%] min-w-0">
        {/* Agent name label */}
        <div className="flex items-center gap-2 mb-1">
          <Text className="text-xs font-medium text-slate-500">
            {message.agent_id
              ? AGENT_NAMES[message.agent_id] || message.agent_id
              : '教学助手'}
          </Text>
          {message.agent_id && (
            <Tag color="green" className="text-[10px] leading-none scale-75">
              {message.agent_id}
            </Tag>
          )}
        </div>

        {/* Thinking process (collapsible) */}
        {message.thinking && (
          <AgentThinking
            thinking={message.thinking}
            agentId={message.agent_id}
          />
        )}

        {/* Main content */}
        <div className="bg-white rounded-2xl rounded-tl-md px-4 py-3 shadow-sm border border-slate-100">
          <p className="text-sm text-slate-700 leading-relaxed whitespace-pre-wrap break-words">
            {message.content}
          </p>

          {/* Citations */}
          {message.citations && message.citations.length > 0 && (
            <div className="mt-2 pt-2 border-t border-slate-100">
              <Text className="text-xs text-slate-400">参考来源:</Text>
              <div className="flex flex-wrap gap-1 mt-1">
                {message.citations.map((c, i) => (
                  <Tag key={i} color="blue" className="text-[10px]">
                    {c.url ? (
                      <a href={c.url} target="_blank" rel="noopener noreferrer">
                        {c.source}
                      </a>
                    ) : (
                      c.source
                    )}
                  </Tag>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Streaming Indicator ──────────────────────────────────────────
function StreamLoadingDots() {
  return (
    <div className="flex mb-4 animate-slide-up">
      <Avatar
        icon={<RobotOutlined />}
        className="mr-2 flex-shrink-0"
        style={{ backgroundColor: '#22C55E' }}
        size={32}
      />
      <div className="bg-white rounded-2xl rounded-tl-md px-5 py-3 shadow-sm border border-slate-100">
        <div className="flex items-center gap-1.5">
          <span className="text-sm text-slate-400">生成中</span>
          <span className="flex gap-1">
            <span
              className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-pulse-dot"
              style={{ animationDelay: '0ms' }}
            />
            <span
              className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-pulse-dot"
              style={{ animationDelay: '150ms' }}
            />
            <span
              className="w-1.5 h-1.5 bg-indigo-400 rounded-full animate-pulse-dot"
              style={{ animationDelay: '300ms' }}
            />
          </span>
        </div>
      </div>
    </div>
  );
}

// ── Main Page Component ──────────────────────────────────────────
export default function TeachingSession() {
  const {
    sendMessage,
    messages,
    isLoading,
    isStreaming,
    currentPhase,
    agentResults,
    structuredData,
    sessionId,
    topic,
    error,
    clearSession,
    clearError,
  } = useTeachingStore();

  const [subjectId, setSubjectId] = useState<number | null>(null);
  const [topicInput, setTopicInput] = useState('');
  const [messageInput, setMessageInput] = useState('');
  const [sessionTitle, setSessionTitle] = useState('');

  const chatEndRef = useRef<HTMLDivElement>(null);
  const messageListRef = useRef<HTMLDivElement>(null);

  // Auto-scroll to bottom
  const scrollToBottom = useCallback(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  }, []);

  useEffect(() => {
    scrollToBottom();
  }, [messages, isStreaming, scrollToBottom]);

  // Parse exercises from structuredData
  const exercisesFromData = (structuredData?.exercises as Exercise[]) || [];

  // Check if first message has been sent
  const hasSession = messages.length > 0 || !!sessionId;
  const canSend =
    messageInput.trim().length > 0 && !isLoading && subjectId !== null && topicInput.trim().length > 0;

  const handleSend = async () => {
    if (!canSend || !subjectId) return;
    if (!hasSession) {
      setSessionTitle(topicInput.trim());
    }
    const msg = messageInput.trim();
    setMessageInput('');
    await sendMessage(subjectId, topicInput.trim(), msg);
  };

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.ctrlKey && e.key === 'Enter') {
      e.preventDefault();
      handleSend();
    }
  };

  const handleNewSession = () => {
    clearSession();
    setSubjectId(null);
    setTopicInput('');
    setMessageInput('');
    setSessionTitle('');
  };

  // Computed session info
  const messageCount = messages.length;
  const latencyMs = agentResults.reduce((sum, r) => sum + r.latency_ms, 0);
  const activeAgents = agentResults.map((r) => r.agent_id);
  const uniqueAgents = [...new Set(activeAgents)];

  return (
    <div className="h-full flex flex-col">
      {/* ── Top Bar ──────────────────────────────────────────────── */}
      <div className="flex items-center justify-between px-6 py-3 bg-white border-b border-slate-200 flex-shrink-0">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg gradient-bg flex items-center justify-center">
            <BookOutlined className="text-white text-sm" />
          </div>
          <div>
            <Text strong className="text-base text-slate-800">
              {sessionTitle || '教学会话'}
            </Text>
            {hasSession && (
              <Text type="secondary" className="text-xs ml-2">
                {topicInput || topic}
              </Text>
            )}
          </div>
        </div>
        <Tooltip title="新建会话">
          <Button
            icon={<ClearOutlined />}
            onClick={handleNewSession}
            disabled={isLoading}
          >
            新会话
          </Button>
        </Tooltip>
      </div>

      {/* ── Error Alert ──────────────────────────────────────────── */}
      {error && (
        <Alert
          type="error"
          message={error}
          showIcon
          closable
          onClose={clearError}
          className="mx-6 mt-3"
        />
      )}

      {/* ── Main Content ─────────────────────────────────────────── */}
      <div className="flex-1 flex overflow-hidden">
        {/* ── Left: Chat Messages ────────────────────────────────── */}
        <div className="flex-1 flex flex-col min-w-0 lg:w-[70%]">
          <div
            ref={messageListRef}
            className="flex-1 overflow-y-auto px-6 py-5"
          >
            {!hasSession && !isLoading ? (
              <div className="h-full flex items-center justify-center">
                <EmptyState
                  description="开始一个新的教学会话"
                  actionLabel="请在下方输入学科和知识点开始"
                  onAction={() => {}}
                />
              </div>
            ) : isLoading && messages.length === 0 ? (
              <LoadingSkeleton rows={6} avatar />
            ) : (
              <>
                {/* Message list */}
                {messages.map((msg, idx) => (
                  <MessageBubble
                    key={idx}
                    message={msg}
                    isLast={idx === messages.length - 1}
                  />
                ))}

                {/* Streaming indicator */}
                {isStreaming && <StreamLoadingDots />}

                {/* Inline exercises from structured data */}
                {exercisesFromData.length > 0 && (
                  <div className="mt-4 mb-4">
                    <Divider orientation="left" plain>
                      <Text className="text-xs text-slate-400">
                        相关练习
                      </Text>
                    </Divider>
                    <div className="grid grid-cols-1 gap-3">
                      {exercisesFromData.map((ex, idx) => (
                        <ExerciseCard key={ex.id || idx} exercise={ex} />
                      ))}
                    </div>
                  </div>
                )}

                {/* HintProgressive */}
                {structuredData?.hints && (
                  <HintProgressive
                    hints={structuredData.hints as string[]}
                    visible={true}
                  />
                )}

                <div ref={chatEndRef} />
              </>
            )}
          </div>

          {/* ── Bottom Input Area ────────────────────────────────── */}
          <div className="flex-shrink-0 border-t border-slate-200 bg-white px-6 py-4">
            {/* Subject & Topic row */}
            <div className="flex items-center gap-3 mb-3">
              <Select
                placeholder="选择学科"
                className="w-36 flex-shrink-0"
                value={subjectId}
                onChange={(v) => setSubjectId(v)}
                options={SUBJECT_LIST.map((s) => ({
                  value: s.id,
                  label: s.name,
                }))}
                disabled={hasSession}
                size="middle"
              />
              <Input
                placeholder="输入知识点..."
                value={topicInput}
                onChange={(e) => setTopicInput(e.target.value)}
                disabled={hasSession}
                className="flex-1"
                size="middle"
              />
            </div>

            {/* Message input row */}
            <div className="flex items-end gap-3">
              <TextArea
                placeholder={hasSession ? '请输入你的问题...' : '请先选择学科和输入知识点，然后输入你的问题...'}
                value={messageInput}
                onChange={(e) => setMessageInput(e.target.value)}
                onKeyDown={handleKeyDown}
                rows={3}
                className="flex-1"
                disabled={isLoading}
                autoSize={{ minRows: 2, maxRows: 6 }}
              />
              <Button
                type="primary"
                icon={<SendOutlined />}
                onClick={handleSend}
                loading={isLoading}
                disabled={!canSend}
                size="large"
                className="!h-10 !rounded-lg"
                style={{ backgroundColor: '#4F46E5' }}
              >
                发送
              </Button>
            </div>
            <div className="flex items-center justify-between mt-2">
              <Text type="secondary" className="text-xs">
                {!hasSession
                  ? '请先选择学科和输入知识点'
                  : 'Ctrl + Enter 发送消息'}
              </Text>
              {subjectId && (
                <Tag color="indigo">
                  {SUBJECT_LIST.find((s) => s.id === subjectId)?.name}
                </Tag>
              )}
            </div>
          </div>
        </div>

        {/* ── Right: Knowledge Panel ─────────────────────────────── */}
        <div className="hidden lg:flex lg:w-[30%] flex-col border-l border-slate-200 bg-slate-50 p-4 overflow-y-auto gap-4 flex-shrink-0">
          {/* Orchestrator Indicator */}
          <OrchestratorIndicator
            currentPhase={currentPhase}
            isActive={isLoading || isStreaming}
          />

          {/* Knowledge Panel */}
          <div className="bg-white rounded-lg border border-slate-200 p-4">
            <Title level={5} className="!mb-3 !text-sm !font-semibold text-slate-700">
              知识面板
            </Title>

            {/* Current topic */}
            {(topicInput || topic) && (
              <div className="mb-3">
                <Text className="text-xs text-slate-400">当前知识点</Text>
                <div className="mt-1 p-2 bg-indigo-50 rounded-lg">
                  <Text className="text-sm font-medium text-indigo-700">
                    {topicInput || topic}
                  </Text>
                </div>
              </div>
            )}

            {/* Subject tag */}
            {subjectId && (
              <div className="mb-3">
                <Text className="text-xs text-slate-400">学科</Text>
                <div className="mt-1">
                  <Tag color="indigo" className="text-sm px-3 py-0.5">
                    {SUBJECT_LIST.find((s) => s.id === subjectId)?.name}
                  </Tag>
                </div>
              </div>
            )}

            {/* Current phase */}
            {currentPhase && (
              <div className="mb-3">
                <Text className="text-xs text-slate-400">当前阶段</Text>
                <div className="mt-1">
                  <Tag color="purple">
                    {PHASE_LABELS[currentPhase.phase] || currentPhase.phase}
                  </Tag>
                </div>
              </div>
            )}

            {!sessionId && !isLoading && (
              <Text type="secondary" className="text-xs">
                开始教学会话后，此处将显示知识面板信息
              </Text>
            )}
          </div>

          {/* Agent Status */}
          <div className="bg-white rounded-lg border border-slate-200 p-4">
            <Title level={5} className="!mb-3 !text-sm !font-semibold text-slate-700">
              智能体状态
            </Title>
            {uniqueAgents.length > 0 ? (
              <div className="space-y-2">
                {agentResults.map((result, idx) => (
                  <div
                    key={idx}
                    className="flex items-center justify-between p-2 bg-slate-50 rounded-lg"
                  >
                    <div className="flex items-center gap-2">
                      <Avatar
                        icon={<RobotOutlined />}
                        size={24}
                        style={{ backgroundColor: '#22C55E' }}
                      />
                      <Text className="text-xs font-medium text-slate-700">
                        {AGENT_NAMES[result.agent_id] || result.agent_id}
                      </Text>
                    </div>
                    <StatusBadge
                      status={result.success ? 'success' : 'error'}
                      label={result.success ? '成功' : '失败'}
                    />
                  </div>
                ))}
                {isStreaming && (
                  <div className="flex items-center justify-between p-2 bg-slate-50 rounded-lg">
                    <div className="flex items-center gap-2">
                      <Avatar
                        icon={<RobotOutlined />}
                        size={24}
                        style={{ backgroundColor: '#3B82F6' }}
                      />
                      <Text className="text-xs font-medium text-slate-700">
                        处理中...
                      </Text>
                    </div>
                    <StatusBadge status="processing" />
                  </div>
                )}
              </div>
            ) : (
              <Text type="secondary" className="text-xs">
                等待智能体启动
              </Text>
            )}
          </div>

          {/* Session Info */}
          {sessionId && (
            <div className="bg-white rounded-lg border border-slate-200 p-4">
              <Title level={5} className="!mb-3 !text-sm !font-semibold text-slate-700">
                会话信息
              </Title>
              <div className="space-y-2">
                <div className="flex items-center justify-between">
                  <Text className="text-xs text-slate-400">
                    <MessageOutlined className="mr-1" />
                    会话ID
                  </Text>
                  <Tooltip title={sessionId}>
                    <Text className="text-xs font-mono text-slate-600">
                      {sessionId.length > 12
                        ? sessionId.slice(0, 12) + '...'
                        : sessionId}
                    </Text>
                  </Tooltip>
                </div>
                <div className="flex items-center justify-between">
                  <Text className="text-xs text-slate-400">
                    <MessageOutlined className="mr-1" />
                    消息数
                  </Text>
                  <Text className="text-xs font-medium text-slate-600">
                    {messageCount}
                  </Text>
                </div>
                {latencyMs > 0 && (
                  <div className="flex items-center justify-between">
                    <Text className="text-xs text-slate-400">
                      <ClockCircleOutlined className="mr-1" />
                      耗时
                    </Text>
                    <Text className="text-xs font-medium text-slate-600">
                      {formatDuration(latencyMs)}
                    </Text>
                  </div>
                )}
              </div>
            </div>
          )}

          {/* Agent skill invocations */}
          {agentResults.length > 0 && (
            <div className="bg-white rounded-lg border border-slate-200 p-4">
              <Title level={5} className="!mb-3 !text-sm !font-semibold text-slate-700">
                技能调用
              </Title>
              {agentResults.map((r, idx) => (
                <div
                  key={idx}
                  className={`p-2 rounded-lg mb-2 border ${
                    r.success
                      ? 'bg-green-50 border-green-200'
                      : 'bg-red-50 border-red-200'
                  }`}
                >
                  <div className="flex items-center gap-2">
                    <Tag color={r.success ? 'green' : 'red'} className="text-xs">
                      {r.skill_name || r.skill_id}
                    </Tag>
                    <Text className="text-xs text-slate-500">
                      {formatDuration(r.latency_ms)}
                    </Text>
                  </div>
                  {r.output && (
                    <Text
                      className="text-xs text-slate-600 mt-1 block"
                      ellipsis={{ rows: 2 }}
                    >
                      {r.output}
                    </Text>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
