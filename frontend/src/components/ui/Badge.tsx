import type { ReactNode } from 'react';
import { cx } from './cx';

export type Tone = 'neutral' | 'brand' | 'low' | 'medium' | 'high' | 'info' | 'outline';
const tones: Record<Tone, string> = {
  neutral: 'bg-surface text-ink-soft ring-line-strong',
  brand: 'bg-brand-50 text-brand-700 ring-brand-200',
  low: 'bg-risk-low-bg text-risk-low ring-risk-low/25',
  medium: 'bg-risk-medium-bg text-risk-medium ring-risk-medium/25',
  high: 'bg-risk-high-bg text-risk-high ring-risk-high/25',
  info: 'bg-info-bg text-info ring-info/25',
  outline: 'bg-panel text-ink-soft ring-line-strong',
};

export function Badge({ tone = 'neutral', children, icon, className, title }: { tone?: Tone; children: ReactNode; icon?: ReactNode; className?: string; title?: string }) {
  return (
    <span title={title} className={cx('inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-medium ring-1 ring-inset whitespace-nowrap', tones[tone], className)}>
      {icon}
      {children}
    </span>
  );
}
