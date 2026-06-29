import { useEffect, useRef } from 'react';
import { useMetricsStore } from '@/stores/metricsStore';

export function useMetricsPolling(intervalMs = 30_000) {
  const fetchDashboard = useMetricsStore((s) => s.fetchDashboard);
  const fetchRetrieval = useMetricsStore((s) => s.fetchRetrieval);
  const fetchAgents = useMetricsStore((s) => s.fetchAgents);
  const fetchQuality = useMetricsStore((s) => s.fetchQuality);
  const intervalRef = useRef<ReturnType<typeof setInterval>>();

  useEffect(() => {
    // Initial fetch
    fetchDashboard();
    fetchRetrieval();
    fetchAgents();
    fetchQuality();

    // Poll at interval
    intervalRef.current = setInterval(() => {
      fetchDashboard();
      fetchRetrieval();
      fetchAgents();
      fetchQuality();
    }, intervalMs);

    return () => {
      if (intervalRef.current) clearInterval(intervalRef.current);
    };
  }, [intervalMs, fetchDashboard, fetchRetrieval, fetchAgents, fetchQuality]);
}
