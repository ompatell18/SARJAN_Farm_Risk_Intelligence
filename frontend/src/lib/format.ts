const dateTime = new Intl.DateTimeFormat('en-IN', { dateStyle: 'medium', timeStyle: 'short' });
const inr = new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR', maximumFractionDigits: 0 });

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : dateTime.format(d);
}

export function formatInr(value: number | null | undefined): string {
  return value === null || value === undefined ? '—' : inr.format(value);
}

export function formatPercent(probability: number | null | undefined, digits = 1): string {
  return probability === null || probability === undefined ? '—' : `${(probability * 100).toFixed(digits)}%`;
}

export function formatNumber(value: unknown, digits = 3): string {
  if (value === null || value === undefined) return 'Not available';
  if (typeof value === 'boolean') return value ? 'Yes' : 'No';
  if (typeof value === 'number') {
    return Number.isInteger(value) ? value.toLocaleString('en-IN') : value.toLocaleString('en-IN', { maximumFractionDigits: digits });
  }
  return String(value);
}

/** SNAKE_CASE / snake_case → "Snake case". */
export function humanize(value: unknown): string {
  if (typeof value !== 'string' || !value) return '—';
  const s = value.replace(/[_-]+/g, ' ').trim().toLowerCase();
  return s.charAt(0).toUpperCase() + s.slice(1);
}

export function shortId(id: string | null | undefined): string {
  return id ? id.slice(0, 8) : '—';
}
