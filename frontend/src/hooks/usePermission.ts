import { useMemo } from 'react';
import { useAuthStore } from '@/stores/authStore';

type Role = 'admin' | 'teacher' | 'student' | 'parent';

export function usePermission() {
  const user = useAuthStore((s) => s.user);

  const role = (user?.role || 'student') as Role;

  return useMemo(
    () => ({
      role,
      isAdmin: role === 'admin',
      isTeacher: role === 'teacher',
      isStudent: role === 'student',
      isParent: role === 'parent',
      canManageUsers: role === 'admin',
      canManageScores: role === 'admin' || role === 'teacher',
      canViewAnalytics: role === 'admin' || role === 'teacher',
      canManageClasses: role === 'admin' || role === 'teacher',
      canViewMetrics: role === 'admin',
      canUploadNotes: true,
      canUseTeaching: true,
      canAccessRoute: (requiredRoles: Role[]) =>
        requiredRoles.length === 0 || requiredRoles.includes(role),
    }),
    [role],
  );
}
