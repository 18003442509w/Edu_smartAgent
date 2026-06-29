import client from './client';
import type {
  TeachingSessionRequest,
  ExerciseRequest,
  ExerciseResponse,
  GradeRequest,
  GradeResponse,
  LearningPathResponse,
  TeachingHistoryItem,
} from '@/types/agent';

export async function createSession(req: TeachingSessionRequest): Promise<Response> {
  const token = localStorage.getItem('access_token');
  return fetch('/api/teaching/session', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Authorization: `Bearer ${token}`,
    },
    body: JSON.stringify(req),
  });
}

export async function generateExercises(req: ExerciseRequest): Promise<ExerciseResponse> {
  const res = await client.post<ExerciseResponse>('/teaching/exercises', req);
  return res.data;
}

export async function gradeAnswer(req: GradeRequest): Promise<GradeResponse> {
  const res = await client.post<GradeResponse>('/teaching/grade', req);
  return res.data;
}

export async function getLearningPath(
  studentId: number,
  subjectId: number,
): Promise<LearningPathResponse> {
  const res = await client.get<LearningPathResponse>(
    `/teaching/learning-path/${studentId}`,
    { params: { subject_id: subjectId } },
  );
  return res.data;
}

export async function getTeachingHistory(
  page = 1,
  pageSize = 20,
): Promise<{ total: number; page: number; page_size: number; items: TeachingHistoryItem[] }> {
  const res = await client.get('/teaching/history', {
    params: { page, page_size: pageSize },
  });
  return res.data;
}
