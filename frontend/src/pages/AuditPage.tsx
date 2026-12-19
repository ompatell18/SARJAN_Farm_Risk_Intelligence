import { Fragment, useState } from 'react';
import { useAuditEvents } from '../api/queries';
import { AUDIT_EVENT_TYPES, type AuditEventResponse, type AuditEventType, type AuditOutcome } from '../api/types';
import { Badge } from '../components/ui/Badge';
import { Card } from '../components/ui/Card';
import { EmptyState, ErrorState, SkeletonRows } from '../components/ui/Feedback';
import { FilterBar, FilterField } from '../components/ui/FilterBar';
import { Input, Select } from '../components/ui/Form';
import { PageHeader } from '../components/ui/PageHeader';
import { Pagination, Table, Td, Th } from '../components/ui/Table';
import { ROLE_LABEL } from '../lib/access';
import { formatDateTime, humanize } from '../lib/format';
import { toIso, useUrlFilters } from '../lib/useFilters';

/** Legacy rows were written before Phase 7 authentication: no verified actor and no recorded outcome. */
export function isLegacyEvent(e: Pick<AuditEventResponse, 'actorVerified' | 'actorId'>): boolean {
  return !e.actorVerified && e.actorId === 'unauthenticated';
}

function OutcomeBadge({ outcome }: { outcome: AuditOutcome | null }) {
  if (outcome === null) return <Badge tone="neutral" title="Outcome was not recorded before Phase 7">Not recorded</Badge>;
  return <Badge tone={outcome === 'SUCCESS' ? 'low' : outcome === 'DENIED' ? 'high' : 'medium'}>{humanize(outcome)}</Badge>;
}

export function AuditPage() {
  const { values: f, page, set, clear } = useUrlFilters(['eventType', 'outcome', 'actorId', 'entityType', 'entityId', 'from', 'to'] as const);
  const [open, setOpen] = useState<string | null>(null);
  const q = useAuditEvents({
    eventType: (f.eventType || undefined) as AuditEventType | undefined,
    outcome: (f.outcome || undefined) as AuditOutcome | undefined,
    actorId: f.actorId || undefined, entityType: f.entityType || undefined, entityId: f.entityId || undefined,
    from: toIso(f.from), to: toIso(f.to), page, size: 25,
  });
  return (
    <>
      <PageHeader eyebrow="Administration" title="Audit events"
        description="The append-only record of security-relevant actions. Records are read-only: they cannot be edited or deleted from Kshetrapal." />
      <Card>
        <FilterBar onClear={clear}>
          <FilterField label="Event type">{(id) => (
            <Select id={id} value={f.eventType} onChange={(e) => set({ eventType: e.target.value })}>
              <option value="">Any</option>{AUDIT_EVENT_TYPES.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
            </Select>)}</FilterField>
          <FilterField label="Outcome">{(id) => (
            <Select id={id} value={f.outcome} onChange={(e) => set({ outcome: e.target.value })}>
              <option value="">Any</option><option value="SUCCESS">Success</option><option value="FAILURE">Failure</option><option value="DENIED">Denied</option>
            </Select>)}</FilterField>
          <FilterField label="Actor ID">{(id) => <Input id={id} value={f.actorId} onChange={(e) => set({ actorId: e.target.value })} placeholder="subject or 'unauthenticated'" />}</FilterField>
          <FilterField label="Target type">{(id) => <Input id={id} value={f.entityType} onChange={(e) => set({ entityType: e.target.value.toUpperCase() })} placeholder="e.g. ASSESSMENT" />}</FilterField>
          <FilterField label="Target ID">{(id) => <Input id={id} value={f.entityId} onChange={(e) => set({ entityId: e.target.value })} />}</FilterField>
          <FilterField label="From">{(id) => <Input id={id} type="datetime-local" value={f.from} onChange={(e) => set({ from: e.target.value })} />}</FilterField>
          <FilterField label="To">{(id) => <Input id={id} type="datetime-local" value={f.to} onChange={(e) => set({ to: e.target.value })} />}</FilterField>
        </FilterBar>
        {q.isPending ? <SkeletonRows rows={8} /> : q.isError ? <div className="p-5"><ErrorState error={q.error} onRetry={() => void q.refetch()} /></div>
          : q.data.items.length === 0 ? <EmptyState title="No audit events match these filters" />
          : <>
              <Table caption="Audit events">
                <thead><tr><Th>Time</Th><Th>Action</Th><Th>Actor</Th><Th>Roles</Th><Th>Outcome</Th><Th>Target</Th><Th>Request ID</Th><Th /></tr></thead>
                <tbody>
                  {q.data.items.map((e) => {
                    const legacy = isLegacyEvent(e);
                    return (
                      <Fragment key={e.eventId}>
                        <tr className={legacy ? 'bg-surface/70' : undefined} data-testid={legacy ? 'legacy-event' : 'audit-event'}>
                          <Td className="whitespace-nowrap text-xs">{formatDateTime(e.occurredAt)}</Td>
                          <Td className="font-medium text-ink">{humanize(e.eventType)}</Td>
                          <Td>
                            <code className="block max-w-[180px] truncate font-mono text-xs" title={e.actorId}>{e.actorId}</code>
                            {legacy ? <Badge tone="neutral" title="Recorded before authentication was introduced (Phase 6)">Legacy · unauthenticated</Badge>
                              : e.actorVerified ? <Badge tone="low">Verified</Badge> : <Badge tone="medium">Unverified</Badge>}
                          </Td>
                          <Td className="text-xs">{e.actorRoles.length ? e.actorRoles.map((r) => ROLE_LABEL[r] ?? r).join(', ') : '—'}</Td>
                          <Td><OutcomeBadge outcome={e.outcome} /></Td>
                          <Td className="text-xs"><div className="text-ink-muted">{e.entityType}</div><code className="block max-w-[160px] truncate font-mono" title={e.entityId}>{e.entityId}</code></Td>
                          <Td><code className="font-mono text-xs">{e.requestId ?? '—'}</code></Td>
                          <Td>
                            <button type="button" className="text-xs font-medium text-brand-700 hover:underline" aria-expanded={open === e.eventId}
                              onClick={() => setOpen(open === e.eventId ? null : e.eventId)}>{open === e.eventId ? 'Hide' : 'Details'}</button>
                          </Td>
                        </tr>
                        {open === e.eventId && (
                          <tr><td colSpan={8} className="border-b border-line bg-surface px-4 py-3">
                            <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-all font-mono text-xs text-ink-soft">{JSON.stringify(e.details, null, 2)}</pre>
                          </td></tr>
                        )}
                      </Fragment>
                    );
                  })}
                </tbody>
              </Table>
              <Pagination page={q.data.page} totalPages={q.data.totalPages} totalElements={q.data.totalElements} label="events" onPage={(p) => set({ page: String(p) })} />
            </>}
      </Card>
    </>
  );
}
