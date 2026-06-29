import { useEffect, useRef, useCallback } from 'react';
import { WS_URL } from '@/utils/constants';
import { useMetricsStore } from '@/stores/metricsStore';

type WsMessageHandler = (data: Record<string, unknown>) => void;

export function useWebSocket(
  path: string,
  onMessage?: WsMessageHandler,
  enabled = true,
) {
  const wsRef = useRef<WebSocket | null>(null);
  const reconnectTimeoutRef = useRef<ReturnType<typeof setTimeout>>();
  const reconnectAttempts = useRef(0);
  const maxReconnectAttempts = 5;

  const connect = useCallback(() => {
    if (!enabled) return;

    try {
      const token = localStorage.getItem('access_token');
      const ws = new WebSocket(`${WS_URL}${path}?token=${token}`);
      wsRef.current = ws;

      ws.onopen = () => {
        reconnectAttempts.current = 0;
        console.log(`WebSocket connected: ${path}`);
      };

      ws.onmessage = (event) => {
        try {
          const data = JSON.parse(event.data);
          onMessage?.(data);
        } catch {
          // Ignore non-JSON messages
        }
      };

      ws.onerror = (err) => {
        console.error('WebSocket error:', err);
      };

      ws.onclose = (event) => {
        if (!event.wasClean && reconnectAttempts.current < maxReconnectAttempts) {
          const delay = Math.min(1000 * Math.pow(2, reconnectAttempts.current), 30_000);
          reconnectAttempts.current += 1;
          reconnectTimeoutRef.current = setTimeout(connect, delay);
        }
      };
    } catch {
      // Connection failed, will retry
    }
  }, [path, onMessage, enabled]);

  useEffect(() => {
    connect();
    return () => {
      if (reconnectTimeoutRef.current) {
        clearTimeout(reconnectTimeoutRef.current);
      }
      if (wsRef.current) {
        wsRef.current.close();
      }
    };
  }, [connect]);

  const send = useCallback((data: Record<string, unknown>) => {
    if (wsRef.current?.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(data));
    }
  }, []);

  return { send };
}

// Hook for real-time metrics updates
export function useMetricsWebSocket(enabled = true) {
  const applyUpdate = useMetricsStore((s) => s.applyRealtimeUpdate);

  return useWebSocket(
    '/metrics',
    (data) => {
      if (data.type === 'metrics_update') {
        applyUpdate(data.data as Record<string, unknown>);
      }
    },
    enabled,
  );
}
