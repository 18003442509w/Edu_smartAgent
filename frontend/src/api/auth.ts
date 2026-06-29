import client from './client';
import type { TokenResponse, LoginRequest, UserResponse } from '@/types/api';

export async function login(data: LoginRequest): Promise<TokenResponse> {
  const res = await client.post<TokenResponse>('/auth/login', {
    username: data.username,
    password: data.password,
  });
  return res.data;
}

export async function getMe(): Promise<UserResponse> {
  const res = await client.get<UserResponse>('/auth/me');
  return res.data;
}

export async function refreshToken(): Promise<TokenResponse> {
  const res = await client.post<TokenResponse>('/auth/refresh');
  return res.data;
}
