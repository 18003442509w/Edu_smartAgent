import { useRef, useCallback } from 'react';

interface SSEEvent {
  event: string;
  data: Record<string, unknown>;
}

type EventHandler = (event: SSEEvent) => void;

export function useAgentStream() {
  const readerRef = useRef<ReadableStreamDefaultReader<Uint8Array> | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

  const startStream = useCallback(
    async (response: Response, onEvent: EventHandler) => {
      abortControllerRef.current = new AbortController();

      try {
        const reader = response.body?.getReader();
        if (!reader) throw new Error('No response body');
        readerRef.current = reader;

        const decoder = new TextDecoder();
        let buffer = '';
        let currentEvent = 'message';

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split('\n');
          buffer = lines.pop() || '';

          for (const line of lines) {
            if (line.startsWith('event: ')) {
              currentEvent = line.slice(7).trim();
            } else if (line.startsWith('data: ')) {
              try {
                const data = JSON.parse(line.slice(6));
                onEvent({ event: currentEvent, data });
                currentEvent = 'message';
              } catch {
                // Skip non-JSON data lines
              }
            }
          }
        }
      } catch (err) {
        if ((err as Error).name !== 'AbortError') {
          throw err;
        }
      }
    },
    [],
  );

  const cancel = useCallback(() => {
    readerRef.current?.cancel();
    abortControllerRef.current?.abort();
  }, []);

  return { startStream, cancel };
}
