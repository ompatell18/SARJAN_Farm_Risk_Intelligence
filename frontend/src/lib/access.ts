import {
  BarChart3, ClipboardCheck, FilePlus2, FileSearch, Gauge, History, LayoutDashboard, MapPinned, ScrollText, ShieldCheck,
  type LucideIcon,
} from 'lucide-react';
import type { Role } from '../api/types';

/**
 * Which roles may open each screen. This is a USER-EXPERIENCE mirror of the backend matrix
 * (docs/06-security/04_authorization_matrix.md): it hides what a role cannot use and blocks typed-in URLs,
 * but the Java API enforces every rule again on every request.
 */
export const SCREEN_ACCESS = {
  dashboard: ['LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST', 'ADMIN'],
  registerParcel: ['LOAN_OFFICER', 'ADMIN'],           // POST /parcels
  parcelManagement: ['ADMIN'],                          // lookup + register (GET/POST /parcels)
  viewParcel: ['LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST', 'ADMIN'],
  createAssessment: ['LOAN_OFFICER', 'ADMIN'],          // POST /assessments
  assessments: ['LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST', 'ADMIN'],
  recordDecision: ['LOAN_OFFICER', 'ADMIN'],            // POST /assessments/{id}/decision
  decisionReview: ['CREDIT_MANAGER', 'ADMIN'],          // GET /decisions
  analysis: ['RISK_ANALYST', 'ADMIN'],                  // indicators + SHAP explorer (GET /assessments/{id})
  modelInfo: ['RISK_ANALYST', 'CREDIT_MANAGER', 'ADMIN'], // GET /model-info
  audit: ['ADMIN'],                                     // GET /audit-events
} as const satisfies Record<string, readonly Role[]>;

export type Screen = keyof typeof SCREEN_ACCESS;

export function canAccess(roles: readonly Role[] | undefined, screen: Screen): boolean {
  if (!roles) return false;
  const allowed: readonly Role[] = SCREEN_ACCESS[screen];
  return roles.some((r) => allowed.includes(r));
}

export interface NavItem {
  label: string;
  to: string;
  icon: LucideIcon;
  screen: Screen;
  /** Roles that see this item in the sidebar (a subset of those allowed to open the screen). */
  shownTo: readonly Role[];
}

/** Sidebar entries per role, as specified for Phase 8. */
export const NAV_ITEMS: readonly NavItem[] = [
  { label: 'Dashboard', to: '/', icon: LayoutDashboard, screen: 'dashboard', shownTo: ['LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST', 'ADMIN'] },
  { label: 'Register parcel', to: '/parcels/new', icon: MapPinned, screen: 'registerParcel', shownTo: ['LOAN_OFFICER'] },
  { label: 'Parcel management', to: '/parcels', icon: MapPinned, screen: 'parcelManagement', shownTo: ['ADMIN'] },
  { label: 'New assessment', to: '/assessments/new', icon: FilePlus2, screen: 'createAssessment', shownTo: ['LOAN_OFFICER'] },
  { label: 'Assessment history', to: '/assessments', icon: History, screen: 'assessments', shownTo: ['LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST', 'ADMIN'] },
  { label: 'Record decisions', to: '/decisions/pending', icon: ClipboardCheck, screen: 'recordDecision', shownTo: ['LOAN_OFFICER'] },
  { label: 'Decision review', to: '/decisions', icon: FileSearch, screen: 'decisionReview', shownTo: ['CREDIT_MANAGER'] },
  { label: 'Indicators & explanations', to: '/analysis', icon: BarChart3, screen: 'analysis', shownTo: ['RISK_ANALYST'] },
  { label: 'Model information', to: '/model', icon: Gauge, screen: 'modelInfo', shownTo: ['CREDIT_MANAGER', 'RISK_ANALYST', 'ADMIN'] },
  { label: 'Audit events', to: '/audit', icon: ScrollText, screen: 'audit', shownTo: ['ADMIN'] },
];

export function navFor(roles: readonly Role[] | undefined): NavItem[] {
  if (!roles) return [];
  return NAV_ITEMS.filter((item) => roles.some((r) => item.shownTo.includes(r)) && canAccess(roles, item.screen));
}

export const ROLE_LABEL: Record<Role, string> = {
  ADMIN: 'Administrator',
  LOAN_OFFICER: 'Loan officer',
  CREDIT_MANAGER: 'Credit manager',
  RISK_ANALYST: 'Risk analyst',
};

export const ROLE_ICON: LucideIcon = ShieldCheck;
