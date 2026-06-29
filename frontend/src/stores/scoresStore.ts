import { create } from 'zustand';
import type { ScoreResponse, ScoreCreate, ScoreUpdate, PaginatedResponse } from '@/types/api';
import * as scoresApi from '@/api/scores';

interface ScoreFilters {
  studentId?: number;
  subjectId?: number;
  examType?: string;
  term?: string;
  startDate?: string;
  endDate?: string;
  sortBy?: string;
  sortOrder?: string;
}

interface ScoresState {
  scores: ScoreResponse[];
  totalScores: number;
  page: number;
  pageSize: number;
  filters: ScoreFilters;
  selectedRows: number[];
  isLoading: boolean;
  error: string | null;
}

interface ScoresActions {
  fetchScores: () => Promise<void>;
  createScore: (data: ScoreCreate) => Promise<boolean>;
  updateScore: (id: number, data: ScoreUpdate) => Promise<boolean>;
  deleteScore: (id: number) => Promise<void>;
  batchCreate: (data: ScoreCreate[]) => Promise<{ created: number; errors: number }>;
  setFilters: (filters: Partial<ScoreFilters>) => void;
  setPage: (page: number) => void;
  setPageSize: (size: number) => void;
  setSelectedRows: (ids: number[]) => void;
  clearError: () => void;
}

type ScoresStore = ScoresState & ScoresActions;

export const useScoresStore = create<ScoresStore>((set, get) => ({
  scores: [],
  totalScores: 0,
  page: 1,
  pageSize: 20,
  filters: {},
  selectedRows: [],
  isLoading: false,
  error: null,

  fetchScores: async () => {
    const { page, pageSize, filters } = get();
    set({ isLoading: true, error: null });
    try {
      const res = await scoresApi.listScores({
        student_id: filters.studentId,
        subject_id: filters.subjectId,
        exam_type: filters.examType,
        term: filters.term,
        start_date: filters.startDate,
        end_date: filters.endDate,
        page,
        page_size: pageSize,
        sort_by: filters.sortBy,
        sort_order: filters.sortOrder,
      });
      set({
        scores: res.items,
        totalScores: res.total,
        page: res.page,
        pageSize: res.page_size,
        isLoading: false,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '加载成绩失败';
      set({ isLoading: false, error: msg });
    }
  },

  createScore: async (data) => {
    set({ isLoading: true, error: null });
    try {
      await scoresApi.createScore(data);
      await get().fetchScores();
      return true;
    } catch {
      set({ isLoading: false });
      return false;
    }
  },

  updateScore: async (id, data) => {
    try {
      await scoresApi.updateScore(id, data);
      set((s) => ({
        scores: s.scores.map((sc) =>
          sc.id === id ? { ...sc, ...data } : sc,
        ),
      }));
      return true;
    } catch {
      return false;
    }
  },

  deleteScore: async (id) => {
    try {
      await scoresApi.deleteScore(id);
      set((s) => ({
        scores: s.scores.filter((sc) => sc.id !== id),
        totalScores: s.totalScores - 1,
      }));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '删除失败';
      set({ error: msg });
    }
  },

  batchCreate: async (data) => {
    set({ isLoading: true, error: null });
    try {
      const result = await scoresApi.batchCreateScores(data);
      set({ isLoading: false });
      await get().fetchScores();
      return { created: result.created, errors: result.errors };
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '批量导入失败';
      set({ isLoading: false, error: msg });
      return { created: 0, errors: data.length };
    }
  },

  setFilters: (filters) =>
    set((s) => ({ filters: { ...s.filters, ...filters }, page: 1 })),
  setPage: (page) => set({ page }),
  setPageSize: (size) => set({ pageSize: size, page: 1 }),
  setSelectedRows: (ids) => set({ selectedRows: ids }),
  clearError: () => set({ error: null }),
}));
