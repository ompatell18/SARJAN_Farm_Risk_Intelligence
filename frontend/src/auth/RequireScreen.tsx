import type { ReactNode } from 'react';
import { useCurrentUser } from '../api/queries';
import { ForbiddenNotice, Spinner } from '../components/ui/Feedback';
import { canAccess, type Screen } from '../lib/access';

/**
 * Route guard (user experience only). Opening a screen by typing its URL shows a "not available" notice
 * when the role from GET /api/v1/me does not allow it. The backend rejects the underlying calls regardless.
 */
export function RequireScreen({ screen, children }: { screen: Screen; children: ReactNode }) {
  const me = useCurrentUser();
  if (me.isPending) return <Spinner />;
  if (!me.data || !canAccess(me.data.roles, screen)) return <ForbiddenNotice />;
  return <>{children}</>;
}
