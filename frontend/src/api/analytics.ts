import client from './client';
import type {
  StudentAnalytics,
  ClassAnalytics,
  GradeOverview,
  EarlyWarningItem,
} from '@/types/education';

export async function getStudentAnalytics(studentId: number): Promise<StudentAnalytics> {
  const res = await client.get<StudentAnalytics>(`/analytics/student/${studentId}`);
  return res.data;
}

export async function getClassAnalytics(
  classId: number,
  subjectId?: number,
): Promise<ClassAnalytics> {
  const res = await client.get<ClassAnalytics>(`/analytics/class/${classId}`, {
    params: { subject_id: subjectId },
  });
  return res.data;
}

export async function getGradeOverview(
  grade: number,
  academicYear: string,
): Promise<GradeOverview> {
  const res = await client.get<GradeOverview>('/analytics/grade', {
    params: { grade, academic_year: academicYear },
  });
  return res.data;
}

export async function getEarlyWarnings(params: {
  risk_level?: string;
  is_resolved?: boolean;
  page?: number;
  page_size?: number;
}): Promise<{ total: number; items: EarlyWarningItem[] }> {
  const res = await client.get('/analytics/early-warning', { params });
  return res.data;
}

export async function resolveWarning(warningId: number): Promise<void> {
  await client.put(`/analytics/early-warning/${warningId}`);
}

export async function generateIntervention(warningId: number): Promise<{
  intervention_plan: string;
  suggested_actions: string[];
}> {
  const res = await client.post(`/analytics/student/${warningId}/report`);
  return res.data;
}
