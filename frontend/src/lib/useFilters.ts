import { useSearchParams } from 'react-router';

/** Filters kept in the URL query string so views can be bookmarked and shared. Values are never trusted for authz. */
export function useUrlFilters<K extends string>(keys: readonly K[]) {
  const [params, setParams] = useSearchParams();
  const values = Object.fromEntries(keys.map((k) => [k, params.get(k) ?? ''])) as Record<K, string>;
  const page = Math.max(0, Number(params.get('page') ?? '0') || 0);
  function set(next: Partial<Record<K | 'page', string>>) {
    const p = new URLSearchParams(params);
    for (const [k, v] of Object.entries(next) as Array<[string, string | undefined]>) {
      if (v) p.set(k, v); else p.delete(k);
    }
    if (!('page' in next)) p.delete('page');
    setParams(p, { replace: true });
  }
  return { values, page, set, clear: () => setParams(new URLSearchParams(), { replace: true }) };
}

/** <input type="datetime-local"> value → ISO-8601 instant for the API (or undefined). */
export function toIso(local: string): string | undefined {
  if (!local) return undefined;
  const d = new Date(local);
  return Number.isNaN(d.getTime()) ? undefined : d.toISOString();
}
