import { create } from 'zustand';
import type { AgentMessage, TaskResult, OrchestrationPhase } from '@/types/agent';
import { createSession, generateExercises, gradeAnswer } from '@/api/teaching';

interface TeachingState {
  sessionId: string | null;
  topic: string;
  messages: AgentMessage[];
  isLoading: boolean;
  isStreaming: boolean;
  currentPhase: OrchestrationPhase | null;
  agentResults: TaskResult[];
  structuredData: Record<string, unknown> | null;
  error: string | null;
}

interface TeachingActions {
  sendMessage: (subjectId: number, topic: string, message: string) => Promise<void>;
  appendStreamChunk: (chunk: Partial<AgentMessage>) => void;
  setPhase: (phase: OrchestrationPhase) => void;
  addAgentResult: (result: TaskResult) => void;
  setStreaming: (v: boolean) => void;
  clearSession: () => void;
  clearError: () => void;
}

type TeachingStore = TeachingState & TeachingActions;

export const useTeachingStore = create<TeachingStore>((set, get) => ({
  sessionId: null,
  topic: '',
  messages: [],
  isLoading: false,
  isStreaming: false,
  currentPhase: null,
  agentResults: [],
  structuredData: null,
  error: null,

  sendMessage: async (subjectId, topic, message) => {
    set({ isLoading: true, isStreaming: true, error: null, topic });

    const userMessage: AgentMessage = {
      role: 'user',
      content: message,
    };
    set((s) => ({ messages: [...s.messages, userMessage] }));

    try {
      const { sessionId } = get();
      const response = await createSession({
        subject_id: subjectId,
        topic,
        message,
        session_id: sessionId,
      });

      if (!response.ok) {
        throw new Error('SSE connection failed');
      }

      const reader = response.body?.getReader();
      if (!reader) throw new Error('No response body');

      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          if (line.startsWith('event: ')) {
            // Store event type
            continue;
          }
          if (line.startsWith('data: ')) {
            try {
              const data = JSON.parse(line.slice(6));

              if (data.session_id) {
                set({ sessionId: data.session_id });
              }

              if (data.message) {
                set((s) => ({
                  messages: [...s.messages, data.message as AgentMessage],
                }));
              }

              if (data.agent_results) {
                set({ agentResults: data.agent_results });
              }

              if (data.structured_data) {
                set({ structuredData: data.structured_data });
              }
            } catch {
              // Skip non-JSON data
            }
          }
        }
      }

      set({ isLoading: false, isStreaming: false });
    } catch (err: unknown) {
      const errMsg = err instanceof Error ? err.message : '发送失败';
      set({ isLoading: false, isStreaming: false, error: errMsg });
    }
  },

  appendStreamChunk: (chunk) => {
    set((s) => {
      const msgs = [...s.messages];
      const last = msgs[msgs.length - 1];
      if (last && last.role === 'assistant') {
        msgs[msgs.length - 1] = {
          ...last,
          content: last.content + (chunk.content || ''),
          thinking: chunk.thinking || last.thinking,
        };
      } else if (chunk.content) {
        msgs.push({
          role: 'assistant',
          content: chunk.content,
          agent_id: chunk.agent_id,
          thinking: chunk.thinking,
        });
      }
      return { messages: msgs };
    });
  },

  setPhase: (phase) => set({ currentPhase: phase }),
  addAgentResult: (result) =>
    set((s) => ({ agentResults: [...s.agentResults, result] })),
  setStreaming: (v) => set({ isStreaming: v }),
  clearSession: () =>
    set({
      sessionId: null,
      topic: '',
      messages: [],
      isLoading: false,
      isStreaming: false,
      currentPhase: null,
      agentResults: [],
      structuredData: null,
      error: null,
    }),
  clearError: () => set({ error: null }),
}));
