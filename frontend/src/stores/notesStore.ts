import { create } from 'zustand';
import type { NoteResponse, NoteSearchResult } from '@/types/education';
import * as notesApi from '@/api/notes';

interface NotesState {
  notes: NoteResponse[];
  currentNote: NoteResponse | null;
  searchResults: NoteSearchResult[];
  totalNotes: number;
  page: number;
  pageSize: number;
  isLoading: boolean;
  isSearching: boolean;
  error: string | null;
}

interface NotesActions {
  fetchNotes: (params?: { page?: number; pageSize?: number; subjectId?: number; search?: string }) => Promise<void>;
  fetchNote: (noteId: number) => Promise<void>;
  uploadNote: (file: File, title: string, subjectId: number) => Promise<NoteResponse | null>;
  deleteNote: (noteId: number) => Promise<void>;
  searchNotes: (query: string) => Promise<void>;
  setPage: (page: number) => void;
  clearError: () => void;
  clearCurrentNote: () => void;
}

type NotesStore = NotesState & NotesActions;

export const useNotesStore = create<NotesStore>((set, get) => ({
  notes: [],
  currentNote: null,
  searchResults: [],
  totalNotes: 0,
  page: 1,
  pageSize: 20,
  isLoading: false,
  isSearching: false,
  error: null,

  fetchNotes: async (params) => {
    const { page, pageSize } = get();
    set({ isLoading: true, error: null });
    try {
      const res = await notesApi.listNotes(
        params?.page ?? page,
        params?.pageSize ?? pageSize,
        params?.subjectId,
        params?.search,
      );
      set({
        notes: res.items,
        totalNotes: res.total,
        page: res.page,
        pageSize: res.page_size,
        isLoading: false,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '加载笔记失败';
      set({ isLoading: false, error: msg });
    }
  },

  fetchNote: async (noteId) => {
    set({ isLoading: true, error: null });
    try {
      const note = await notesApi.getNote(noteId);
      set({ currentNote: note, isLoading: false });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '加载笔记详情失败';
      set({ isLoading: false, error: msg });
    }
  },

  uploadNote: async (file, title, subjectId) => {
    set({ isLoading: true, error: null });
    try {
      const note = await notesApi.uploadNote(file, title, subjectId);
      set({ isLoading: false });
      return note;
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '上传笔记失败';
      set({ isLoading: false, error: msg });
      return null;
    }
  },

  deleteNote: async (noteId) => {
    try {
      await notesApi.deleteNote(noteId);
      set((s) => ({
        notes: s.notes.filter((n) => n.id !== noteId),
        totalNotes: s.totalNotes - 1,
      }));
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '删除笔记失败';
      set({ error: msg });
    }
  },

  searchNotes: async (query) => {
    set({ isSearching: true, error: null });
    try {
      const res = await notesApi.searchNotes(query);
      set({ searchResults: res.results, isSearching: false });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : '搜索失败';
      set({ isSearching: false, error: msg });
    }
  },

  setPage: (page) => set({ page }),
  clearError: () => set({ error: null }),
  clearCurrentNote: () => set({ currentNote: null }),
}));
