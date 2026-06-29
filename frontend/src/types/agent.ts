// ── Agent Types ────────────────────────────────────────────────

export interface AgentMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
  agent_id?: string;
  skill_id?: string;
  thinking?: string;
  citations?: Citation[];
}

export interface Citation {
  source: string;
  reference: string;
  url?: string;
}

export interface TaskResult {
  agent_id: string;
  agent_name: string;
  skill_id: string;
  skill_name: string;
  success: boolean;
  output: string;
  confidence: number;
  latency_ms: number;
  token_usage: Record<string, number>;
  error?: string;
}

export interface AgentStatus {
  agent_id: string;
  agent_name: string;
  status: 'online' | 'offline' | 'processing' | 'error';
  current_task?: string;
  tasks_completed: number;
  avg_latency_ms: number;
  success_rate: number;
}

export interface ConflictResult {
  conflict_id: string;
  agents_involved: string[];
  conflicting_outputs: {
    agent_id: string;
    output: string;
    evidence: string[];
  }[];
  resolution: 'auto_resolved' | 'escalated_to_human';
  resolved_output?: string;
  resolved_by?: string;
  resolution_reason?: string;
}

export interface TeachingSessionResult {
  session_id: string;
  intent: string;
  message: AgentMessage;
  confidence: number;
  latency_ms: number;
  token_usage: Record<string, number>;
  structured_data?: Record<string, unknown>;
  agent_results?: TaskResult[];
  conflicts?: ConflictResult[];
}

export interface OrchestrationPhase {
  phase: 'classifying' | 'planning' | 'routing' | 'aggregating' | 'arbitrating';
  status: 'pending' | 'running' | 'completed' | 'error';
  started_at?: string;
  completed_at?: string;
}

// ── Exercise Types ─────────────────────────────────────────────

export interface Exercise {
  id?: string;
  question: string;
  question_type: 'multiple_choice' | 'fill_blank' | 'essay' | 'short_answer';
  options?: string[];
  correct_answer?: string;
  explanation?: string;
  topic_tag?: string;
  difficulty?: 'easy' | 'medium' | 'hard';
}

export interface ExerciseRequest {
  subject_id: number;
  topic: string;
  difficulty?: string;
  count: number;
}

export interface ExerciseResponse {
  exercises: Exercise[];
  generated_by: string | null;
}

export interface GradeRequest {
  student_id: number;
  subject_id: number;
  exercise_id?: string;
  student_answer: string;
  correct_answer?: string;
}

export interface GradeResponse {
  is_correct: boolean;
  score: number;
  feedback: string;
  error_pattern: string | null;
  improvement_hint: string | null;
}

// ── Learning Path Types ────────────────────────────────────────

export interface LearningPathResponse {
  student_id: number;
  subject_id: number;
  current_node_id: string | null;
  completed_nodes: string[] | null;
  milestones: Record<string, unknown> | null;
  status: string;
  updated_at: string;
}

// ── Teaching Session Types ─────────────────────────────────────

export interface TeachingSessionRequest {
  subject_id?: number;
  topic?: string;
  message: string;
  session_id?: string | null;
}

export interface TeachingHistoryItem {
  session_id: string;
  intent: string;
  success?: boolean;
  latency_ms?: number;
  token_usage?: Record<string, number>;
  routed_agents?: string[];
  created_at: string;
  topic?: string;
  message_count?: number;
}
