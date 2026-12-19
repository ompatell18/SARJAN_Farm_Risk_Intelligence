import { AlertTriangle, Check } from 'lucide-react';
import { cx } from '../ui/cx';

export type StageStatus = 'pending' | 'current' | 'completed' | 'warning' | 'blocked';

export interface Stage {
  id: string;
  label: string;
  description: string;
  status: StageStatus;
  stepLabel?: string;
  stepNumber?: string;
}

/**
 * Horizontal multi-stage progress tracker. A stage is clickable only when it's completed (go back and review)
 * or current; pending/blocked stages are not reachable until their validations pass.
 */
export function StageProgress({ stages, onJump }: { stages: Stage[]; onJump: (id: string) => void }) {
  const gridCols = stages.length >= 6 ? 'sm:grid-cols-3 lg:grid-cols-6' : 'sm:grid-cols-5';
  return (
    <ol className={cx('relative mb-6 grid gap-2 overflow-x-auto rounded-2xl border border-line bg-panel p-4 shadow-sm', gridCols)}
      aria-label="Farm registration progress">
      {stages.map((s, i) => {
        const clickable = s.status === 'completed' || s.status === 'current';
        const tone =
          s.status === 'current' ? 'border-brand-500 bg-brand-50/40' :
          s.status === 'completed' ? 'border-brand-200 bg-panel' :
          s.status === 'warning' ? 'border-risk-medium/40 bg-risk-medium-bg/30' :
          s.status === 'blocked' ? 'border-risk-high/40 bg-risk-high-bg/20' :
          'border-line bg-surface/60';
        const circle =
          s.status === 'current' ? 'bg-brand-700 text-white' :
          s.status === 'completed' ? 'bg-brand-600 text-white' :
          s.status === 'warning' ? 'bg-risk-medium text-white' :
          s.status === 'blocked' ? 'bg-risk-high text-white' :
          'bg-surface text-ink-muted ring-1 ring-line-strong';
        return (
          <li key={s.id} aria-current={s.status === 'current' ? 'step' : undefined}>
            <button type="button" disabled={!clickable} onClick={() => onJump(s.id)}
              className={cx('group flex w-full items-start gap-3 rounded-xl border p-3 text-left transition',
                tone, clickable ? 'hover:border-brand-500 hover:bg-brand-50/60' : 'cursor-not-allowed opacity-80')}>
              <span className={cx('mt-0.5 inline-flex size-7 shrink-0 items-center justify-center rounded-full text-xs font-semibold', circle)}>
                {s.status === 'completed' ? <Check className="size-3.5" aria-hidden />
                  : s.status === 'warning' || s.status === 'blocked' ? <AlertTriangle className="size-3.5" aria-hidden />
                  : (s.stepNumber ?? i + 1)}
              </span>
              <span className="min-w-0">
                <span className="block text-[11px] font-semibold uppercase tracking-wider text-brand-600">
                  {s.stepLabel ?? `Stage ${i + 1}`}
                </span>
                <span className="block truncate text-sm font-semibold text-ink">{s.label}</span>
                <span className="mt-0.5 block text-xs text-ink-muted">{s.description}</span>
              </span>
            </button>
          </li>
        );
      })}
    </ol>
  );
}
