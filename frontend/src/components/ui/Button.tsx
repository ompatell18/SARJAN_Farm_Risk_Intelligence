import { Loader2 } from 'lucide-react';
import type { ButtonHTMLAttributes, ReactNode } from 'react';
import { Link, type LinkProps } from 'react-router';
import { cx } from './cx';

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger';
const base = 'inline-flex items-center justify-center gap-2 rounded-lg text-sm font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-60 whitespace-nowrap';
const sizes = { sm: 'h-8 px-3', md: 'h-10 px-4' } as const;
const variants: Record<Variant, string> = {
  primary: 'bg-brand-700 text-white hover:bg-brand-800 shadow-sm',
  secondary: 'border border-line-strong bg-panel text-ink hover:bg-brand-50',
  ghost: 'text-ink-soft hover:bg-brand-50 hover:text-ink',
  danger: 'bg-risk-high text-white hover:brightness-95',
};

export function Button({ variant = 'primary', size = 'md', loading, icon, children, className, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: keyof typeof sizes; loading?: boolean; icon?: ReactNode }) {
  return (
    <button type="button" {...rest} disabled={rest.disabled || loading} aria-busy={loading || undefined}
      className={cx(base, sizes[size], variants[variant], className)}>
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
}

export function ButtonLink({ variant = 'primary', size = 'md', icon, children, className, ...rest }:
  LinkProps & { variant?: Variant; size?: keyof typeof sizes; icon?: ReactNode }) {
  return (
    <Link {...rest} className={cx(base, sizes[size], variants[variant], className)}>
      {icon}
      {children}
    </Link>
  );
}
