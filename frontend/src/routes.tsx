import { lazy, Suspense, type ComponentType, type ReactNode } from 'react';
import type { RouteObject } from 'react-router';
import { RequireScreen } from './auth/RequireScreen';
import { AppShell } from './components/layout/AppShell';
import { Spinner } from './components/ui/Feedback';
import type { Screen } from './lib/access';
import { DashboardPage } from './pages/DashboardPage';
import { LandingPage } from './pages/LandingPage';
import { LoginPage } from './pages/LoginPage';
import { NotFoundPage } from './pages/NotFoundPage';

/**
 * Route-level code splitting (Phase 9): the shell and the dashboard (the landing page) are in the main bundle; every
 * other screen is a separate chunk loaded on first visit. The role guard runs before the chunk is requested, so a
 * user never downloads a screen their role may not open.
 */
function page<K extends string>(load: () => Promise<Record<K, ComponentType>>, name: K) {
  const C = lazy<ComponentType>(() => load().then((m) => ({ default: m[name] })));
  return <Suspense fallback={<Spinner label="Loading…" />}><C /></Suspense>;
}

const guard = (screen: Screen, el: ReactNode) => <RequireScreen screen={screen}>{el}</RequireScreen>;

export const routes: RouteObject[] = [
  // Public pages (outside the AppShell): landing + sign-in.
  { path: '/', element: <LandingPage /> },
  { path: '/login', element: <LoginPage /> },
  // Report route is OUTSIDE the AppShell so the printable page has no sidebar/header on print.
  {
    path: '/assessments/:assessmentId/report/:audience',
    element: guard('assessments', page(() => import('./pages/ReportPage'), 'ReportPage')),
  },
  {
    path: '/',
    element: <AppShell />,
    children: [
      { path: 'dashboard', element: guard('dashboard', <DashboardPage />) },
      { path: 'parcels', element: guard('parcelManagement', page(() => import('./pages/ParcelManagementPage'), 'ParcelManagementPage')) },
      { path: 'parcels/new', element: guard('registerParcel', page(() => import('./pages/ParcelRegisterPage'), 'ParcelRegisterPage')) },
      { path: 'parcels/new-farm', element: guard('registerParcel', page(() => import('./pages/NewFarmPage'), 'NewFarmPage')) },
      { path: 'parcels/:parcelId', element: guard('viewParcel', page(() => import('./pages/ParcelDetailPage'), 'ParcelDetailPage')) },
      { path: 'assessments', element: guard('assessments', page(() => import('./pages/AssessmentListPage'), 'AssessmentListPage')) },
      { path: 'assessments/new', element: guard('createAssessment', page(() => import('./pages/AssessmentNewPage'), 'AssessmentNewPage')) },
      { path: 'assessments/:assessmentId', element: guard('assessments', page(() => import('./pages/AssessmentDetailPage'), 'AssessmentDetailPage')) },
      { path: 'assessments/:assessmentId/decision', element: guard('recordDecision', page(() => import('./pages/DecisionPage'), 'DecisionPage')) },
      { path: 'decisions', element: guard('decisionReview', page(() => import('./pages/DecisionReviewPage'), 'DecisionReviewPage')) },
      { path: 'decisions/pending', element: guard('recordDecision', page(() => import('./pages/PendingDecisionsPage'), 'PendingDecisionsPage')) },
      { path: 'analysis', element: guard('analysis', page(() => import('./pages/AnalysisPage'), 'AnalysisPage')) },
      { path: 'model', element: guard('modelInfo', page(() => import('./pages/ModelInfoPage'), 'ModelInfoPage')) },
      { path: 'audit', element: guard('audit', page(() => import('./pages/AuditPage'), 'AuditPage')) },
      { path: '*', element: <NotFoundPage /> },
    ],
  },
];
