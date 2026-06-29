// ── Constants ──────────────────────────────────────────────────

export const API_BASE_URL = '/api';
export const WS_URL = `${window.location.protocol === 'https:' ? 'wss:' : 'ws:'}//${window.location.host}/ws`;

export const ROLE_LABELS: Record<string, string> = {
  admin: '管理员',
  teacher: '教师',
  student: '学生',
  parent: '家长',
};

export const ROLE_COLORS: Record<string, string> = {
  admin: '#7C3AED',
  teacher: '#3B82F6',
  student: '#22C55E',
  parent: '#F59E0B',
};

export const SUBJECT_LIST = [
  { id: 1, name: '语文' },
  { id: 2, name: '数学' },
  { id: 3, name: '英语' },
  { id: 4, name: '物理' },
  { id: 5, name: '化学' },
  { id: 6, name: '生物' },
  { id: 7, name: '历史' },
  { id: 8, name: '地理' },
  { id: 9, name: '政治' },
  { id: 10, name: '信息技术' },
];

export const DIFFICULTY_LABELS: Record<string, string> = {
  easy: '简单',
  medium: '中等',
  hard: '困难',
};

export const DIFFICULTY_COLORS: Record<string, string> = {
  easy: '#22C55E',
  medium: '#F59E0B',
  hard: '#EF4444',
};

export const EXAM_TYPE_LABELS: Record<string, string> = {
  quiz: '小测',
  midterm: '期中',
  final: '期末',
  practice: '练习',
  other: '其他',
};

export const RISK_LEVEL_LABELS: Record<string, string> = {
  high: '高风险',
  medium: '中风险',
  low: '低风险',
};

export const RISK_LEVEL_COLORS: Record<string, string> = {
  high: '#EF4444',
  medium: '#F59E0B',
  low: '#22C55E',
};

export const AGENT_NAMES: Record<string, string> = {
  'teaching-agent': '教学智能体',
  'notetaking-agent': '笔记智能体',
  'analytics-agent': '分析智能体',
};

export const AGENT_COLORS: Record<string, string> = {
  'teaching-agent': '#4F46E5',
  'notetaking-agent': '#22C55E',
  'analytics-agent': '#F59E0B',
};

export const ORCHESTRATION_PHASES = [
  'classifying',
  'planning',
  'routing',
  'aggregating',
  'arbitrating',
] as const;

export const PHASE_LABELS: Record<string, string> = {
  classifying: '意图分类',
  planning: '任务规划',
  routing: '智能路由',
  aggregating: '结果聚合',
  arbitrating: '冲突仲裁',
};

export const PHASE_COLORS: Record<string, string> = {
  classifying: '#3B82F6',
  planning: '#8B5CF6',
  routing: '#F59E0B',
  aggregating: '#22C55E',
  arbitrating: '#EF4444',
};

export const METRICS_THRESHOLDS = {
  success_rate: { good: 0.9, warning: 0.75 },
  hallucination_rate: { good: 0.02, warning: 0.05 },
  user_satisfaction: { good: 0.85, warning: 0.7 },
  mrr: { good: 0.85, warning: 0.65 },
  recall: { good: 0.9, warning: 0.7 },
};

export const PAGE_SIZE_OPTIONS = [10, 20, 50, 100];
export const DEFAULT_PAGE_SIZE = 20;
