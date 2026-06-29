import { lazy, Suspense } from 'react';
import { Routes, Route, Navigate } from 'react-router-dom';
import { Spin } from 'antd';
import AppLayout from '@/components/layout/AppLayout';
import AuthGuard from '@/components/common/AuthGuard';
import ErrorBoundary from '@/components/common/ErrorBoundary';

const LoginPage = lazy(() => import('@/pages/LoginPage'));
const DashboardPage = lazy(() => import('@/pages/DashboardPage'));

// Teaching
const TeachingSession = lazy(() => import('@/pages/teaching/TeachingSession'));
const ExerciseCenter = lazy(() => import('@/pages/teaching/ExerciseCenter'));
const LearningPath = lazy(() => import('@/pages/teaching/LearningPath'));
const TeachingHistory = lazy(() => import('@/pages/teaching/TeachingHistory'));

// Notes
const NoteUpload = lazy(() => import('@/pages/notes/NoteUpload'));
const NoteBrowse = lazy(() => import('@/pages/notes/NoteBrowse'));
const NoteDetail = lazy(() => import('@/pages/notes/NoteDetail'));
const FlashcardReview = lazy(() => import('@/pages/notes/FlashcardReview'));
const MindmapView = lazy(() => import('@/pages/notes/MindmapView'));
const NoteSearch = lazy(() => import('@/pages/notes/NoteSearch'));

// Analytics
const StudentAnalytics = lazy(() => import('@/pages/analytics/StudentAnalytics'));
const ClassAnalytics = lazy(() => import('@/pages/analytics/ClassAnalytics'));
const GradeOverview = lazy(() => import('@/pages/analytics/GradeOverview'));
const EarlyWarning = lazy(() => import('@/pages/analytics/EarlyWarning'));

// Scores
const ScoreList = lazy(() => import('@/pages/scores/ScoreList'));
const ScoreInput = lazy(() => import('@/pages/scores/ScoreInput'));
const ScoreVisualize = lazy(() => import('@/pages/scores/ScoreVisualize'));
const ScoreExport = lazy(() => import('@/pages/scores/ScoreExport'));

// Users
const UserList = lazy(() => import('@/pages/users/UserList'));
const UserDetail = lazy(() => import('@/pages/users/UserDetail'));
const RoleManager = lazy(() => import('@/pages/users/RoleManager'));
const ClassManager = lazy(() => import('@/pages/users/ClassManager'));

// Metrics
const MetricsDashboard = lazy(() => import('@/pages/metrics/MetricsDashboard'));
const RetrievalMetrics = lazy(() => import('@/pages/metrics/RetrievalMetrics'));
const AgentMetrics = lazy(() => import('@/pages/metrics/AgentMetrics'));
const QualityMetrics = lazy(() => import('@/pages/metrics/QualityMetrics'));

const PageLoader = () => (
  <div className="flex items-center justify-center h-96">
    <Spin size="large"><span className="mt-4 text-gray-400">加载中...</span></Spin>
  </div>
);

function App() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageLoader />}>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route
            path="/"
            element={
              <AuthGuard>
                <AppLayout />
              </AuthGuard>
            }
          >
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="dashboard" element={<DashboardPage />} />
            <Route path="teaching">
              <Route index element={<Navigate to="session" replace />} />
              <Route path="session" element={<TeachingSession />} />
              <Route path="exercises" element={<ExerciseCenter />} />
              <Route path="learning-path" element={<LearningPath />} />
              <Route path="history" element={<TeachingHistory />} />
            </Route>
            <Route path="notes">
              <Route index element={<Navigate to="browse" replace />} />
              <Route path="upload" element={<NoteUpload />} />
              <Route path="browse" element={<NoteBrowse />} />
              <Route path=":noteId" element={<NoteDetail />} />
              <Route path="flashcards" element={<FlashcardReview />} />
              <Route path="mindmap" element={<MindmapView />} />
              <Route path="search" element={<NoteSearch />} />
            </Route>
            <Route path="analytics">
              <Route index element={<Navigate to="student" replace />} />
              <Route path="student" element={<StudentAnalytics />} />
              <Route path="class" element={<ClassAnalytics />} />
              <Route path="grade" element={<GradeOverview />} />
              <Route path="early-warning" element={<EarlyWarning />} />
            </Route>
            <Route path="scores">
              <Route index element={<Navigate to="list" replace />} />
              <Route path="list" element={<ScoreList />} />
              <Route path="input" element={<ScoreInput />} />
              <Route path="visualize" element={<ScoreVisualize />} />
              <Route path="export" element={<ScoreExport />} />
            </Route>
            <Route path="users">
              <Route index element={<Navigate to="list" replace />} />
              <Route path="list" element={<UserList />} />
              <Route path=":userId" element={<UserDetail />} />
              <Route path="roles" element={<RoleManager />} />
              <Route path="classes" element={<ClassManager />} />
            </Route>
            <Route path="metrics">
              <Route index element={<Navigate to="dashboard" replace />} />
              <Route path="dashboard" element={<MetricsDashboard />} />
              <Route path="retrieval" element={<RetrievalMetrics />} />
              <Route path="agents" element={<AgentMetrics />} />
              <Route path="quality" element={<QualityMetrics />} />
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}

export default App;
