import type { Role } from '../api/types';

/** The four seeded Keycloak users, re-used as demo identities. */
export interface DemoUser {
  subject: string;
  username: string;
  roles: Role[];
}

export const DEMO_USERS: Record<Role, DemoUser> = {
  ADMIN: {
    subject: '8c0fe1e0-3d7a-4a5b-9c2e-7c7f6d2a3b11',
    username: 'dev-admin',
    roles: ['ADMIN'],
  },
  LOAN_OFFICER: {
    subject: '7b41d5c8-9e2f-4b3a-8d1a-2c5e4f6a7b22',
    username: 'dev-officer',
    roles: ['LOAN_OFFICER'],
  },
  CREDIT_MANAGER: {
    subject: '6a52c4e7-8d1e-4c2a-9f3b-1d4e5a6b7c33',
    username: 'dev-manager',
    roles: ['CREDIT_MANAGER'],
  },
  RISK_ANALYST: {
    subject: '5b63d5f8-7c2d-4e1a-8e4c-0e3f5a6b7c44',
    username: 'dev-analyst',
    roles: ['RISK_ANALYST'],
  },
};

const STORAGE_KEY = 'kshetrapal.demo.role';
const VALID_ROLES: readonly Role[] = ['ADMIN', 'LOAN_OFFICER', 'CREDIT_MANAGER', 'RISK_ANALYST'];

function isRole(value: string | null): value is Role {
  return value !== null && (VALID_ROLES as readonly string[]).includes(value);
}

/** Read the active demo role: ?role= in URL wins (and is persisted), else localStorage, else ADMIN. */
export function getDemoRole(): Role {
  if (typeof window === 'undefined') return 'ADMIN';
  const urlRole = new URLSearchParams(window.location.search).get('role')?.toUpperCase() ?? null;
  if (isRole(urlRole)) {
    window.localStorage.setItem(STORAGE_KEY, urlRole);
    return urlRole;
  }
  const stored = window.localStorage.getItem(STORAGE_KEY);
  return isRole(stored) ? stored : 'ADMIN';
}

export function setDemoRole(role: Role): void {
  if (typeof window === 'undefined') return;
  window.localStorage.setItem(STORAGE_KEY, role);
}

export function getDemoUser(): DemoUser {
  return DEMO_USERS[getDemoRole()];
}
