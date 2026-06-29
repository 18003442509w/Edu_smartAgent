import client from './client';
import type { PaginatedResponse } from '@/types/api';
import type {
  NoteResponse,
  FlashcardDeck,
  MindmapNode,
  NoteSearchResponse,
} from '@/types/education';

export async function uploadNote(file: File, title: string, subjectId: number) {
  const formData = new FormData();
  formData.append('file', file);
  formData.append('title', title);
  formData.append('subject_id', String(subjectId));
  const res = await client.post<NoteResponse>('/notes/upload', formData, {
    headers: { 'Content-Type': 'multipart/form-data' },
    timeout: 120_000,
  });
  return res.data;
}

export async function listNotes(
  page = 1,
  pageSize = 20,
  subjectId?: number,
  search?: string,
): Promise<PaginatedResponse<NoteResponse>> {
  const res = await client.get('/notes/', {
    params: { page, page_size: pageSize, subject_id: subjectId, search },
  });
  return res.data;
}

export async function getNote(noteId: number): Promise<NoteResponse> {
  const res = await client.get<NoteResponse>(`/notes/${noteId}`);
  return res.data;
}

export async function updateNote(
  noteId: number,
  data: { title?: string; content?: Record<string, unknown> },
): Promise<NoteResponse> {
  const res = await client.put<NoteResponse>(`/notes/${noteId}`, data);
  return res.data;
}

export async function deleteNote(noteId: number): Promise<void> {
  await client.delete(`/notes/${noteId}`);
}

export async function generateFlashcards(noteId: number): Promise<FlashcardDeck> {
  const res = await client.post<FlashcardDeck>(`/notes/${noteId}/flashcards`);
  return res.data;
}

export async function getMindmap(noteId: number): Promise<MindmapNode> {
  const res = await client.get<MindmapNode>(`/notes/${noteId}/mindmap`);
  return res.data;
}

export async function searchNotes(
  query: string,
  searchType: 'keyword' | 'vector' | 'graph' | 'hybrid' = 'hybrid',
  page = 1,
  pageSize = 20,
): Promise<NoteSearchResponse> {
  const res = await client.get<NoteSearchResponse>('/notes/search', {
    params: { q: query, search_type: searchType, page, page_size: pageSize },
  });
  return res.data;
}
