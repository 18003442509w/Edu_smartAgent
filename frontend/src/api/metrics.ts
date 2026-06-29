import client from './client';
import type {
  DashboardMetrics,
  RetrievalMetrics,
  AgentMetricsResponse,
  QualityMetricsResponse,
  ContextMetrics,
  MetricsTrends,
  EvolutionStats,
} from '@/types/metrics';

export async function getDashboardMetrics(): Promise<DashboardMetrics> {
  const res = await client.get<DashboardMetrics>('/metrics/dashboard');
  return res.data;
}

export async function getRetrievalMetrics(): Promise<RetrievalMetrics> {
  const res = await client.get<RetrievalMetrics>('/metrics/retrieval');
  return res.data;
}

export async function getAgentMetrics(): Promise<AgentMetricsResponse> {
  const res = await client.get<AgentMetricsResponse>('/metrics/agents');
  return res.data;
}

export async function getQualityMetrics(): Promise<QualityMetricsResponse> {
  const res = await client.get<QualityMetricsResponse>('/metrics/quality');
  return res.data;
}

export async function getContextMetrics(): Promise<ContextMetrics> {
  const res = await client.get<ContextMetrics>('/metrics/context');
  return res.data;
}

export async function getMetricsTrends(
  metricName?: string,
  days = 30,
): Promise<MetricsTrends> {
  const res = await client.get<MetricsTrends>('/metrics/trends', {
    params: { metric_name: metricName, days },
  });
  return res.data;
}

export async function getEvolutionStats(): Promise<EvolutionStats> {
  const res = await client.get<EvolutionStats>('/metrics/evolution');
  return res.data;
}
