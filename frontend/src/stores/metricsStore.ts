import { create } from 'zustand';
import type {
  DashboardMetrics,
  RetrievalMetrics,
  AgentMetricsResponse,
  QualityMetricsResponse,
  ContextMetrics,
  MetricsTrends,
  EvolutionStats,
} from '@/types/metrics';
import * as metricsApi from '@/api/metrics';

interface MetricsState {
  dashboard: DashboardMetrics | null;
  retrieval: RetrievalMetrics | null;
  agents: AgentMetricsResponse | null;
  quality: QualityMetricsResponse | null;
  context: ContextMetrics | null;
  trends: MetricsTrends | null;
  evolution: EvolutionStats | null;
  realtimeUpdate: Record<string, unknown> | null;
  isLoading: boolean;
  error: string | null;
}

interface MetricsActions {
  fetchDashboard: () => Promise<void>;
  fetchRetrieval: () => Promise<void>;
  fetchAgents: () => Promise<void>;
  fetchQuality: () => Promise<void>;
  fetchContext: () => Promise<void>;
  fetchTrends: (metricName?: string, days?: number) => Promise<void>;
  fetchEvolution: () => Promise<void>;
  applyRealtimeUpdate: (data: Record<string, unknown>) => void;
  clearError: () => void;
}

type MetricsStore = MetricsState & MetricsActions;

export const useMetricsStore = create<MetricsStore>((set) => ({
  dashboard: null,
  retrieval: null,
  agents: null,
  quality: null,
  context: null,
  trends: null,
  evolution: null,
  realtimeUpdate: null,
  isLoading: false,
  error: null,

  fetchDashboard: async () => {
    set({ isLoading: true, error: null });
    try {
      const data = await metricsApi.getDashboardMetrics();
      set({ dashboard: data, isLoading: false });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '加载仪表盘数据失败';
      set({ isLoading: false, error: msg });
    }
  },

  fetchRetrieval: async () => {
    try {
      const data = await metricsApi.getRetrievalMetrics();
      set({ retrieval: data });
    } catch { /* silently handle */ }
  },

  fetchAgents: async () => {
    try {
      const data = await metricsApi.getAgentMetrics();
      set({ agents: data });
    } catch { /* silently handle */ }
  },

  fetchQuality: async () => {
    try {
      const data = await metricsApi.getQualityMetrics();
      set({ quality: data });
    } catch { /* silently handle */ }
  },

  fetchContext: async () => {
    try {
      const data = await metricsApi.getContextMetrics();
      set({ context: data });
    } catch { /* silently handle */ }
  },

  fetchTrends: async (metricName, days) => {
    try {
      const data = await metricsApi.getMetricsTrends(metricName, days);
      set({ trends: data });
    } catch { /* silently handle */ }
  },

  fetchEvolution: async () => {
    try {
      const data = await metricsApi.getEvolutionStats();
      set({ evolution: data });
    } catch { /* silently handle */ }
  },

  applyRealtimeUpdate: (data) => set({ realtimeUpdate: data }),
  clearError: () => set({ error: null }),
}));
