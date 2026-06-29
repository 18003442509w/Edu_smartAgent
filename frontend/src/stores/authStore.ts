import { create } from 'zustand';
import type { UserResponse, TokenResponse } from '@/types/api';
import * as authApi from '@/api/auth';

interface AuthState {
  user: UserResponse | null;
  token: string | null;
  isAuthenticated: boolean;
  isLoading: boolean;
  error: string | null;
}

interface AuthActions {
  login: (username: string, password: string) => Promise<boolean>;
  logout: () => void;
  fetchUser: () => Promise<void>;
  refreshToken: () => Promise<boolean>;
  init: () => void;
  clearError: () => void;
}

type AuthStore = AuthState & AuthActions;

export const useAuthStore = create<AuthStore>((set, get) => ({
  user: null,
  token: null,
  isAuthenticated: false,
  isLoading: false,
  error: null,

  init: () => {
    const token = localStorage.getItem('access_token');
    const userStr = localStorage.getItem('user');
    if (token) {
      try {
        const user = userStr ? JSON.parse(userStr) : null;
        set({ token, user, isAuthenticated: !!user });
      } catch {
        set({ token, user: null, isAuthenticated: false });
      }
    }
  },

  login: async (username: string, password: string) => {
    set({ isLoading: true, error: null });
    try {
      const res: TokenResponse = await authApi.login({ username, password });
      localStorage.setItem('access_token', res.access_token);
      localStorage.setItem('user', JSON.stringify(res.user));
      set({
        token: res.access_token,
        user: res.user,
        isAuthenticated: true,
        isLoading: false,
        error: null,
      });
      return true;
    } catch (err: unknown) {
      const message = err instanceof Error ? err.message : '登录失败';
      set({ isLoading: false, error: message });
      return false;
    }
  },

  logout: () => {
    localStorage.removeItem('access_token');
    localStorage.removeItem('user');
    set({ user: null, token: null, isAuthenticated: false });
    window.location.href = '/login';
  },

  fetchUser: async () => {
    try {
      const user = await authApi.getMe();
      localStorage.setItem('user', JSON.stringify(user));
      set({ user, isAuthenticated: true });
    } catch {
      // Token may be expired, try refresh or logout
      const refreshed = await get().refreshToken();
      if (!refreshed) {
        get().logout();
      }
    }
  },

  refreshToken: async () => {
    try {
      const res = await authApi.refreshToken();
      localStorage.setItem('access_token', res.access_token);
      localStorage.setItem('user', JSON.stringify(res.user));
      set({ token: res.access_token, user: res.user });
      return true;
    } catch {
      set({ token: null, user: null, isAuthenticated: false });
      return false;
    }
  },

  clearError: () => set({ error: null }),
}));
