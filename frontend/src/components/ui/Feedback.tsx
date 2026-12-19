import { AlertTriangle, Info, Inbox, Loader2, RotateCw, ShieldAlert, XCircle } from 'lucide-react';
import type { ReactNode } from 'react';
import { ApiError, friendlyMessage } from '../../api/errors';
import { Button } from './Button';
import { cx } from './cx';

export function Spinner({ label = 'Loading…' }: { label?: string }) {
  return (
    <div role="status" className="flex items-center justify-center gap-2 py-10 text-sm text-ink-muted">
      <Loader2 className="size-4 animate-spin" aria-hidden />
      <span>{label}</span>
    </div>
  );
}

export function SkeletonRows({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-2 p-5" aria-hidden>
      {Array.from({ length: rows }, (_, i) => <div key={i} className="h-9 animate-pulse rounded-md bg-surface" />)}
    </div>
  );
}

export function EmptyState({ title, children, action, icon }: { title: string; children?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex flex-col items-center px-6 py-12 text-center">
      <span className="mb-3 rounded-full bg-brand-50 p-3 text-brand-600" aria-hidden>{icon ?? <Inbox className="size-5" />}</span>
      <p className="font-medium text-ink">{title}</p>
      {children && <div className="mt-1 max-w-md text-sm text-ink-muted">{children}</div>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

type AlertTone = 'info' | 'warning' | 'error' | 'success';
const alertTones: Record<AlertTone, { box: string; icon: ReactNode }> = {
  info: { box: 'border-info/25 bg-info-bg text-info', icon: <Info className="size-4" /> },
  warning: { box: 'border-risk-medium/25 bg-risk-medium-bg text-risk-medium', icon: <AlertTriangle className="size-4" /> },
  error: { box: 'border-risk-high/25 bg-risk-high-bg text-risk-high', icon: <XCircle className="size-4" /> },
  success: { box: 'border-risk-low/25 bg-risk-low-bg text-risk-low', icon: <Info className="size-4" /> },
};

export function Alert({ tone = 'info', title, children, className }: { tone?: AlertTone; title?: ReactNode; children?: ReactNode; className?: string }) {
  return (
    <div role={tone === 'error' ? 'alert' : 'note'} className={cx('flex gap-3 rounded-lg border px-4 py-3 text-sm', alertTones[tone].box, className)}>
      <span className="mt-0.5 shrink-0" aria-hidden>{alertTones[tone].icon}</span>
      <div className="min-w-0 text-ink-soft">
        {title && <p className="font-medium text-ink">{title}</p>}
        {children && <div className={title ? 'mt-0.5' : ''}>{children}</div>}
      </div>
    </div>
  );
}

/** Error panel for a failed query or mutation: friendly text, validation details, request id, retry. */
export function ErrorState({ error, onRetry, title }: { error: unknown; onRetry?: () => void; title?: string }) {
  const api = error instanceof ApiError ? error : null;
  if (api?.isForbidden) {
    return (
      <Alert tone="warning" title="Not permitted">
        {friendlyMessage(error)} If you think you need access, ask an administrator to review your Keycloak role.
      </Alert>
    );
  }
  return (
    <Alert tone="error" title={title ?? 'Could not load this information'}>
      <p>{friendlyMessage(error)}</p>
      {api && api.errors.length > 0 && (
        <ul className="mt-2 list-disc space-y-0.5 pl-5">{api.errors.map((e) => <li key={e}>{e}</li>)}</ul>
      )}
      <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-ink-muted">
        {api?.requestId && <span>Request ID <code className="font-mono">{api.requestId}</code></span>}
        {onRetry && (
          <Button size="sm" variant="secondary" icon={<RotateCw className="size-3.5" />} onClick={onRetry}>Retry</Button>
        )}
      </div>
    </Alert>
  );
}

export function ForbiddenNotice() {
  return (
    <EmptyState title="This screen is not available for your role" icon={<ShieldAlert className="size-5" />}>
      Access is decided by your Keycloak role and enforced by the Kshetrapal API. Contact an administrator if you need this screen.
    </EmptyState>
  );
}
