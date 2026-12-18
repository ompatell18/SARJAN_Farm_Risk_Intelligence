import { Search } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useAssessments } from '../../api/queries';
import { Button } from '../ui/Button';
import { Input } from '../ui/Form';

/**
 * Finds a parcel by ID. The Core API has no parcel list endpoint (see docs/07-frontend/09_known_limitations.md),
 * so suggestions are the parcel IDs found in the most recent assessments, labelled as such.
 */
export function ParcelLookup({ onSelect, initial = '' }: { onSelect: (parcelId: string) => void; initial?: string }) {
  const [value, setValue] = useState(initial);
  const recent = useAssessments({ size: 50 });
  const suggestions = [...new Set((recent.data?.items ?? []).map((a) => a.parcelId))].slice(0, 12);
  function submit(e: FormEvent) {
    e.preventDefault();
    if (value.trim()) onSelect(value.trim());
  }
  return (
    <div>
      <form onSubmit={submit} className="flex gap-2" role="search">
        <label htmlFor="parcel-lookup" className="sr-only">Parcel ID</label>
        <Input id="parcel-lookup" placeholder="Parcel ID, e.g. SYN-PB-LDH-000001" value={value} onChange={(e) => setValue(e.target.value)} autoComplete="off" />
        <Button type="submit" icon={<Search className="size-4" />} disabled={!value.trim()}>Find</Button>
      </form>
      {suggestions.length > 0 && (
        <div className="mt-3">
          <p className="mb-1.5 text-xs text-ink-muted">Parcels from the 50 most recent assessments:</p>
          <div className="flex flex-wrap gap-1.5">
            {suggestions.map((p) => (
              <button key={p} type="button" onClick={() => { setValue(p); onSelect(p); }}
                className="rounded-full border border-line-strong bg-panel px-2.5 py-1 font-mono text-xs text-ink-soft hover:border-brand-500 hover:text-brand-700">
                {p}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
