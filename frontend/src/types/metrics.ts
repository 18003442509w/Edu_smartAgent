// ── Metrics Types ──────────────────────────────────────────────

export interface MetricsSnapshot {
  metric_name: string;
  metric_value: number;
  dimensions?: Record<string, unknown>;
  recorded_at: string;
}

export interface DashboardMetrics {
  users: {
    total: number;
    by_role: Record<string, number>;
  };
  orchestrations: {
    total_last_7d: number;
    successful: number;
    success_rate: number;
    avg_latency_ms: number;
  };
  alerts: {
    active: number;
  };
  latest_metrics: {
    metric_name: string | null;
    metric_value: number | null;
    recorded_at: string | null;
  };
  generated_at: string;
}

export interface RetrievalMetrics {
  mrr: number;
  ndcg: number;
  recall: number;
  precision: number;
  context_hit_rate: number;
  data_points: number;
  generated_at: string;
}

export interface AgentMetric {
  agent_id: string;
  agent_name: string;
  total_tasks: number;
  success_tasks: number;
  avg_latency_ms: number;
  routed_count: number;
  conflict_count: number;
}

export interface AgentMetricsResponse {
  agents: AgentMetric[];
  generated_at: string;
}

export interface QualityMetricsResponse {
  response_accuracy: number;
  pedagogical_score: number;
  engagement_score: number;
  personalization_score: number;
  safety_violations: number;
  hallucination_rate: number;
  user_satisfaction: number;
  data_points: number;
  generated_at: string;
}

export interface ContextMetrics {
  token_hit_rate: number;
  cache_hit_rate: number;
  context_hit_rate: number;
  avg_context_tokens: number;
  data_points: number;
  generated_at: string;
}

export interface MetricsTrends {
  metric_name: string | null;
  days: number;
  start_date: string;
  end_date: string;
  trends: Record<string, { value: number; dimensions?: unknown; recorded_at: string }[]>;
  total_data_points: number;
}

export interface EvolutionStats {
  task_success_rate: number;
  dag_template_reuse: number;
  evolution_cycles: number;
  optimization_count: number;
  trend_improvement_pct: number;
  data_points: number;
  generated_at: string;
}

// ── WebSocket Event Types ──────────────────────────────────────

export interface WsMetricsUpdate {
  type: 'metrics_update';
  data: Partial<DashboardMetrics>;
}

export interface WsTeachingEvent {
  type: 'message' | 'thinking' | 'structured_data' | 'agent_result' | 'done' | 'error';
  data: Record<string, unknown>;
  session_id?: string;
}
