import type { ReactNode } from 'react';
import { Button } from './Button';

export function FilterBar({ children, onClear }: { children: ReactNode; onClear: () => void }) {
  return (
    <div className="flex flex-wrap items-end gap-3 border-b border-line px-5 py-4" role="group" aria-label="Filters">
      {children}
      <Button variant="ghost" size="sm" onClick={onClear}>Clear filters</Button>
    </div>
  );
}

export function FilterField({ label, children }: { label: string; children: (id: string) => ReactNode }) {
  const id = `f-${label.toLowerCase().replace(/\W+/g, '-')}`;
  return (
    <div className="min-w-[150px]">
      <label htmlFor={id} className="mb-1 block text-xs font-medium text-ink-muted">{label}</label>
      {children(id)}
    </div>
  );
}
