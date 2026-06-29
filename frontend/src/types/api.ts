// ── API Response Types ─────────────────────────────────────────

export interface PaginationParams {
  page: number;
  page_size: number;
}

export interface PaginatedResponse<T> {
  total: number;
  page: number;
  page_size: number;
  items: T[];
}

export interface ApiError {
  detail: string;
  code?: string;
  errors?: Record<string, string[]>;
}

export interface TokenResponse {
  access_token: string;
  token_type: 'bearer';
  expires_in: number;
  user: UserResponse;
}

export interface LoginRequest {
  username: string;
  password: string;
}

// ── User Types ─────────────────────────────────────────────────

export interface UserResponse {
  id: number;
  username: string;
  real_name: string;
  role: 'admin' | 'teacher' | 'student' | 'parent';
  student_number: string | null;
  avatar_url: string | null;
  created_at: string;
  updated_at: string;
  is_deleted: boolean;
}

export interface UserCreate {
  username: string;
  password: string;
  real_name: string;
  role: string;
  student_number?: string;
  avatar_url?: string;
}

export interface UserUpdate {
  real_name?: string;
  role?: string;
  student_number?: string;
  avatar_url?: string;
  is_deleted?: boolean;
}

// ── Class Types ────────────────────────────────────────────────

export interface ClassResponse {
  id: number;
  name: string;
  grade: number;
  academic_year: string;
  head_teacher_id: number | null;
  created_at: string;
}

export interface ClassCreate {
  name: string;
  grade: number;
  academic_year: string;
  head_teacher_id?: number;
}

// ── Score Types ────────────────────────────────────────────────

export interface ScoreDetail {
  id: number;
  question_number: number;
  topic_tag: string | null;
  is_correct: boolean;
  student_answer: string | null;
  correct_answer: string | null;
  error_pattern: string | null;
}

export interface ScoreResponse {
  id: number;
  student_id: number;
  subject_id: number;
  exam_type: string;
  score_value: number;
  total_score: number;
  exam_date: string;
  term: string;
  grade_rank: number | null;
  created_at: string;
  updated_at: string;
  details: ScoreDetail[] | null;
}

export interface ScoreCreate {
  student_id: number;
  subject_id: number;
  exam_type: string;
  score_value: number;
  total_score: number;
  exam_date: string;
  term: string;
  grade_rank?: number;
  details?: {
    question_number: number;
    topic_tag?: string;
    is_correct: boolean;
    student_answer?: string;
    correct_answer?: string;
    error_pattern?: string;
  }[];
}

export interface ScoreUpdate {
  score_value?: number;
  exam_type?: string;
  grade_rank?: number;
}

export interface ScoreStatsResponse {
  mean: number;
  median: number;
  std: number;
  max: number;
  min: number;
  count: number;
  distribution: Record<string, number>;
}

export interface ScoreVisualizationData {
  trend: { exam_date: string; score_value: number; exam_type: string }[];
  distribution: Record<string, number>;
  ranking: { student_id: number; student_name: string; score_value: number; rank: number }[];
}

export interface BatchImportResult {
  total_submitted: number;
  created: number;
  errors: number;
  items: ScoreResponse[];
  error_details: { index: number; error: string }[];
}
