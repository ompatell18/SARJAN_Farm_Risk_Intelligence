import { Check } from 'lucide-react';
import { cx } from './cx';

export function Stepper({ steps, current }: { steps: string[]; current: number }) {
  return (
    <ol className="mb-6 flex flex-wrap items-center gap-2" aria-label="Progress">
      {steps.map((s, i) => {
        const done = i < current;
        const active = i === current;
        return (
          <li key={s} className="flex items-center gap-2" aria-current={active ? 'step' : undefined}>
            <span className={cx('flex size-7 items-center justify-center rounded-full text-xs font-semibold ring-1',
              done && 'bg-brand-700 text-white ring-brand-700', active && 'bg-brand-50 text-brand-700 ring-brand-500',
              !done && !active && 'bg-panel text-ink-muted ring-line-strong')}>
              {done ? <Check className="size-3.5" aria-hidden /> : i + 1}
            </span>
            <span className={cx('text-sm', active ? 'font-medium text-ink' : 'text-ink-muted')}>{s}</span>
            {i < steps.length - 1 && <span className="mx-1 hidden h-px w-8 bg-line-strong sm:block" aria-hidden />}
          </li>
        );
      })}
    </ol>
  );
}
