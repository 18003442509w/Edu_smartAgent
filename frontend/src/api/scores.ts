import client from './client';
import type { PaginatedResponse } from '@/types/api';
import type {
  ScoreResponse,
  ScoreCreate,
  ScoreUpdate,
  ScoreStatsResponse,
  ScoreVisualizationData,
  BatchImportResult,
} from '@/types/api';

export async function listScores(params: {
  student_id?: number;
  subject_id?: number;
  exam_type?: string;
  term?: string;
  start_date?: string;
  end_date?: string;
  page?: number;
  page_size?: number;
  sort_by?: string;
  sort_order?: string;
}): Promise<PaginatedResponse<ScoreResponse>> {
  const res = await client.get('/scores/', { params });
  return res.data;
}

export async function createScore(data: ScoreCreate): Promise<ScoreResponse> {
  const res = await client.post<ScoreResponse>('/scores/', data);
  return res.data;
}

export async function batchCreateScores(data: ScoreCreate[]): Promise<BatchImportResult> {
  const res = await client.post<BatchImportResult>('/scores/batch', data);
  return res.data;
}

export async function updateScore(scoreId: number, data: ScoreUpdate): Promise<ScoreResponse> {
  const res = await client.put<ScoreResponse>(`/scores/${scoreId}`, data);
  return res.data;
}

export async function deleteScore(scoreId: number): Promise<void> {
  await client.delete(`/scores/${scoreId}`);
}

export async function getScoreStats(params: {
  student_id?: number;
  subject_id?: number;
  exam_type?: string;
  term?: string;
  start_date?: string;
  end_date?: string;
}): Promise<ScoreStatsResponse> {
  const res = await client.get<ScoreStatsResponse>('/scores/stats', { params });
  return res.data;
}

export async function getScoreVisualize(params: {
  student_id?: number;
  subject_id?: number;
  term?: string;
}): Promise<ScoreVisualizationData> {
  const res = await client.get<ScoreVisualizationData>('/scores/visualize', { params });
  return res.data;
}

export async function exportScores(params: {
  format?: string;
  student_id?: number;
  subject_id?: number;
  exam_type?: string;
  term?: string;
  start_date?: string;
  end_date?: string;
}): Promise<Blob> {
  const res = await client.get('/scores/export', {
    params,
    responseType: 'blob',
  });
  return res.data;
}
