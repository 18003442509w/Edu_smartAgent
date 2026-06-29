// ── Validation Utilities ───────────────────────────────────────

export function validateUsername(username: string): { valid: boolean; message?: string } {
  if (!username) {
    return { valid: false, message: '请输入用户名' };
  }
  if (username.length < 3) {
    return { valid: false, message: '用户名至少3个字符' };
  }
  if (username.length > 64) {
    return { valid: false, message: '用户名不超过64个字符' };
  }
  if (!/^[a-zA-Z0-9_]+$/.test(username)) {
    return { valid: false, message: '用户名只能包含字母、数字和下划线' };
  }
  return { valid: true };
}

export function validatePassword(password: string): { valid: boolean; message?: string } {
  if (!password) {
    return { valid: false, message: '请输入密码' };
  }
  if (password.length < 6) {
    return { valid: false, message: '密码至少6个字符' };
  }
  if (password.length > 128) {
    return { valid: false, message: '密码不超过128个字符' };
  }
  return { valid: true };
}

export function validateScore(
  score: number,
  totalScore: number,
): { valid: boolean; message?: string } {
  if (score < 0) {
    return { valid: false, message: '分数不能为负数' };
  }
  if (totalScore < 0) {
    return { valid: false, message: '总分不能为负数' };
  }
  if (score > totalScore) {
    return { valid: false, message: '得分不能超过总分' };
  }
  return { valid: true };
}

export function validateStudentNumber(
  sn: string,
): { valid: boolean; message?: string } {
  if (sn && sn.length > 32) {
    return { valid: false, message: '学号不超过32个字符' };
  }
  return { valid: true };
}

export function validateRealName(name: string): { valid: boolean; message?: string } {
  if (!name || name.trim().length === 0) {
    return { valid: false, message: '请输入真实姓名' };
  }
  if (name.length > 128) {
    return { valid: false, message: '姓名不超过128个字符' };
  }
  return { valid: true };
}
