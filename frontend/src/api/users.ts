import client from './client';
import type { PaginatedResponse } from '@/types/api';
import type {
  UserResponse,
  UserCreate,
  UserUpdate,
  ClassResponse,
  ClassCreate,
} from '@/types/api';

// ── Users ──────────────────────────────────────────────────────

export async function listUsers(params: {
  role?: string;
  search?: string;
  page?: number;
  page_size?: number;
}): Promise<PaginatedResponse<UserResponse>> {
  const res = await client.get('/users/', { params });
  return res.data;
}

export async function createUser(data: UserCreate): Promise<UserResponse> {
  const res = await client.post<UserResponse>('/users/', data);
  return res.data;
}

export async function updateUser(userId: number, data: UserUpdate): Promise<UserResponse> {
  const res = await client.put<UserResponse>(`/users/${userId}`, data);
  return res.data;
}

export async function deleteUser(userId: number): Promise<void> {
  await client.delete(`/users/${userId}`);
}

export async function getUserRoles(): Promise<string[]> {
  const res = await client.get<string[]>('/users/roles');
  return res.data;
}

// ── Classes ────────────────────────────────────────────────────

export async function getClasses(params: {
  grade?: number;
  academic_year?: string;
}): Promise<ClassResponse[]> {
  const res = await client.get<{ items: ClassResponse[] }>('/users/classes', { params });
  return res.data.items;
}

export async function createClass(data: ClassCreate): Promise<ClassResponse> {
  const res = await client.post<ClassResponse>('/users/classes', data);
  return res.data;
}

export async function getClassStudents(classId: number): Promise<UserResponse[]> {
  const res = await client.get<UserResponse[]>(`/users/classes/${classId}/students`);
  return res.data;
}

export async function enrollStudent(classId: number, studentId: number): Promise<void> {
  await client.post(`/users/classes/${classId}/students`, { student_id: studentId });
}

export async function removeStudent(classId: number, studentId: number): Promise<void> {
  await client.delete(`/users/classes/${classId}/students/${studentId}`);
}
