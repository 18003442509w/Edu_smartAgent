// ── Education Domain Types ─────────────────────────────────────

import type { PaginatedResponse } from './api';

// ── Note Types ─────────────────────────────────────────────────

export interface NoteResponse {
  id: number;
  owner_id: number;
  title: string;
  subject_id: number;
  subject_name?: string;
  difficulty?: string;
  content: StructuredNoteContent;
  summary?: string;
  flashcards_count?: number;
  created_at: string;
  updated_at: string;
}

export interface StructuredNoteContent {
  knowledge_points: KnowledgePoint[];
  difficulties: DifficultyItem[];
  exercises: NoteExercise[];
}

export interface KnowledgePoint {
  id: string;
  title: string;
  content: string;
  confidence_level?: number;
  related_concepts?: string[];
}

export interface DifficultyItem {
  id: string;
  description: string;
  resolution?: string;
  severity?: 'low' | 'medium' | 'high';
}

export interface NoteExercise {
  id: string;
  question: string;
  answer: string;
  type: string;
  difficulty?: string;
}

export interface NoteListResponse extends PaginatedResponse<NoteResponse> {}

export interface FlashcardItem {
  id: string;
  front: string;
  back: string;
  note_id: number;
  status?: 'new' | 'learning' | 'mastered';
}

export interface FlashcardDeck {
  id: string;
  note_id: number;
  title: string;
  cards: FlashcardItem[];
  created_at: string;
}

export interface MindmapNode {
  id: string;
  label: string;
  children?: MindmapNode[];
  type?: 'topic' | 'subtopic' | 'detail';
  color?: string;
  expanded?: boolean;
}

export interface NoteSearchResult {
  id: number;
  title: string;
  relevance_score: number;
  match_type: 'keyword' | 'vector' | 'graph';
  snippet: string;
  highlights: string[];
  created_at: string;
}

export interface NoteSearchResponse {
  total: number;
  query: string;
  results: NoteSearchResult[];
}

// ── Analytics Types ────────────────────────────────────────────

export interface StudentAnalytics {
  student: {
    id: number;
    real_name: string;
    username: string;
    grade?: number;
    class_name?: string;
  };
  overview: {
    overall_score: number;
    subject_scores: Record<string, number>;
    trend: { date: string; value: number }[];
    radar: { subject: string; score: number }[];
  };
  weaknesses: {
    subject: string;
    topic: string;
    severity: 'high' | 'medium' | 'low';
    error_count: number;
    description: string;
  }[];
  recommendations: {
    category: string;
    suggestion: string;
    priority: 'high' | 'medium' | 'low';
    actionable: string;
  }[];
  growth_report: {
    milestones: { date: string; description: string; score_change: number }[];
    summary: string;
  };
  risk_assessment: {
    risk_level: 'high' | 'medium' | 'low';
    factors: string[];
    suggested_interventions: string[];
  };
}

export interface ClassAnalytics {
  class_id: number;
  class_name: string;
  overview: {
    average: number;
    highest: number;
    lowest: number;
    std_dev: number;
    pass_rate: number;
    student_count: number;
  };
  distribution: { range: string; count: number }[];
  ranking: { student_id: number; student_name: string; score: number; rank: number }[];
  top_performers: { student_id: number; student_name: string; average: number }[];
  bottom_performers: { student_id: number; student_name: string; average: number }[];
  common_weaknesses: { topic: string; error_rate: number; student_count: number }[];
  comparison_with_grade: { metric: string; class_value: number; grade_value: number }[];
}

export interface GradeOverview {
  grade: number;
  academic_year: string;
  classes: {
    class_id: number;
    class_name: string;
    average: number;
    pass_rate: number;
    student_count: number;
  }[];
  subject_boxplot: {
    subject: string;
    min: number;
    q1: number;
    median: number;
    q3: number;
    max: number;
    outliers: number[];
  }[];
  year_over_year_trend: { year: string; average: number; pass_rate: number }[];
  curriculum_alignment: { subject: string; alignment_score: number }[];
}

export interface EarlyWarningItem {
  id: number;
  student_id: number;
  student_name: string;
  class_name?: string;
  risk_level: 'high' | 'medium' | 'low';
  category: string;
  description: string;
  factors: string[];
  suggested_interventions: string[];
  is_resolved: boolean;
  resolved_at: string | null;
  created_at: string;
}
