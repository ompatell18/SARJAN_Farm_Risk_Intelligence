import { ArrowUpRight, MapPinned, Search, Sparkles } from 'lucide-react';
import { useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { useAssessments } from '../api/queries';
import type { AssessmentStatus, RiskSummary } from '../api/types';
import { RiskBandBadge, StatusBadge } from '../components/assessment/Badges';
import { Badge } from '../components/ui/Badge';
import { Button, ButtonLink } from '../components/ui/Button';
import { Card } from '../components/ui/Card';
import { EmptyState, ErrorState, SkeletonRows } from '../components/ui/Feedback';
import { FilterBar, FilterField } from '../components/ui/FilterBar';
import { Input, Select } from '../components/ui/Form';
import { PageHeader } from '../components/ui/PageHeader';
import { Table, Td, Th } from '../components/ui/Table';
import { formatDateTime } from '../lib/format';

interface ParcelRow {
  parcelId: string;
  latestAssessmentId: string;
  latestStatus: AssessmentStatus;
  latestRisk: RiskSummary | null;
  hasOfficerDecision: boolean;
  lastAssessedAt: string;
  assessmentCount: number;
}

export function ParcelManagementPage() {
  const navigate = useNavigate();
  const q = useAssessments({ size: 100 });
  const [search, setSearch] = useState('');
  const [riskFilter, setRiskFilter] = useState('');
  const [decisionFilter, setDecisionFilter] = useState('');

  const parcels = useMemo<ParcelRow[]>(() => {
    const items = q.data?.items ?? [];
    const byParcel = new Map<string, ParcelRow>();
    for (const a of items) {
      const existing = byParcel.get(a.parcelId);
      if (!existing) {
        byParcel.set(a.parcelId, {
          parcelId: a.parcelId,
          latestAssessmentId: a.assessmentId,
          latestStatus: a.status,
          latestRisk: a.risk,
          hasOfficerDecision: a.hasOfficerDecision,
          lastAssessedAt: a.createdAt,
          assessmentCount: 1,
        });
      } else {
        existing.assessmentCount += 1;
        if (a.createdAt > existing.lastAssessedAt) {
          existing.latestAssessmentId = a.assessmentId;
          existing.latestStatus = a.status;
          existing.latestRisk = a.risk;
          existing.hasOfficerDecision = a.hasOfficerDecision;
          existing.lastAssessedAt = a.createdAt;
        }
      }
    }
    return [...byParcel.values()].sort((a, b) => b.lastAssessedAt.localeCompare(a.lastAssessedAt));
  }, [q.data]);

  const filtered = useMemo(() => {
    const needle = search.trim().toLowerCase();
    return parcels.filter((p) => {
      if (needle && !p.parcelId.toLowerCase().includes(needle)) return false;
      if (riskFilter === 'NONE') {
        if (p.latestStatus === 'COMPLETED' && p.latestRisk) return false;
      } else if (riskFilter) {
        if (p.latestStatus !== 'COMPLETED' || p.latestRisk?.band !== riskFilter) return false;
      }
      if (decisionFilter === 'DECIDED' && !p.hasOfficerDecision) return false;
      if (decisionFilter === 'PENDING' && (p.hasOfficerDecision || p.latestStatus === 'FAILED')) return false;
      return true;
    });
  }, [parcels, search, riskFilter, decisionFilter]);

  function clearFilters() {
    setSearch('');
    setRiskFilter('');
    setDecisionFilter('');
  }

  function openExactParcel() {
    const id = search.trim();
    if (id) navigate(`/parcels/${encodeURIComponent(id)}`);
  }

  return (
    <>
      <PageHeader
        eyebrow="Administration"
        title="Parcel management"
        description="Browse assessed farm parcels, filter by risk band or decision status, look up any parcel by ID, or register a new farm."
        actions={
          <ButtonLink to="/parcels/new-farm" icon={<Sparkles className="size-4" aria-hidden />}>
            Add new farm
          </ButtonLink>
        }
      />

      <Card>
        <FilterBar onClear={clearFilters}>
          <FilterField label="Search Parcel ID">
            {(id) => (
              <div className="flex gap-1.5">
                <Input
                  id={id}
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Filter or enter exact ID…"
                  autoComplete="off"
                />
                {search.trim() && (
                  <Button type="button" size="sm" variant="secondary" onClick={openExactParcel} icon={<Search className="size-3.5" aria-hidden />}>
                    Open
                  </Button>
                )}
              </div>
            )}
          </FilterField>
          <FilterField label="Latest risk band">
            {(id) => (
              <Select id={id} value={riskFilter} onChange={(e) => setRiskFilter(e.target.value)}>
                <option value="">All</option>
                <option value="Low">Low</option>
                <option value="Medium">Medium</option>
                <option value="High">High</option>
                <option value="NONE">No score</option>
              </Select>
            )}
          </FilterField>
          <FilterField label="Decision status">
            {(id) => (
              <Select id={id} value={decisionFilter} onChange={(e) => setDecisionFilter(e.target.value)}>
                <option value="">All</option>
                <option value="PENDING">Pending decision</option>
                <option value="DECIDED">Decided</option>
              </Select>
            )}
          </FilterField>
        </FilterBar>

        {q.isPending ? (
          <SkeletonRows rows={6} />
        ) : q.isError ? (
          <div className="p-5">
            <ErrorState error={q.error} onRetry={() => void q.refetch()} />
          </div>
        ) : parcels.length === 0 ? (
          <EmptyState
            icon={<MapPinned className="size-5" />}
            title="No parcels assessed yet"
            action={
              <ButtonLink to="/parcels/new-farm" icon={<Sparkles className="size-4" aria-hidden />}>
                Add new farm
              </ButtonLink>
            }
          >
            Register a new farm parcel to start running agricultural indicator analysis and AI risk assessments.
          </EmptyState>
        ) : filtered.length === 0 ? (
          <EmptyState
            icon={<Search className="size-5" />}
            title="No parcels match these filters"
            action={
              search.trim() ? (
                <Button type="button" variant="secondary" onClick={openExactParcel} icon={<ArrowUpRight className="size-4" aria-hidden />}>
                  Look up “{search.trim()}” directly
                </Button>
              ) : (
                <Button type="button" variant="secondary" onClick={clearFilters}>
                  Clear filters
                </Button>
              )
            }
          >
            Try adjusting your search or filter criteria, or look up an exact Parcel ID directly.
          </EmptyState>
        ) : (
          <>
            <Table caption="Farm parcels">
              <thead>
                <tr>
                  <Th>Parcel ID</Th>
                  <Th>Latest risk</Th>
                  <Th>Decision</Th>
                  <Th>Assessments</Th>
                  <Th>Last assessed</Th>
                  <Th className="text-right">Actions</Th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((p) => (
                  <tr key={p.parcelId} className="hover:bg-surface/40">
                    <Td>
                      <Link
                        to={`/parcels/${encodeURIComponent(p.parcelId)}`}
                        className="font-mono text-xs font-semibold text-brand-700 hover:underline"
                      >
                        {p.parcelId}
                      </Link>
                    </Td>
                    <Td>
                      {p.latestStatus === 'COMPLETED' && p.latestRisk ? (
                        <span className="inline-flex items-center gap-2">
                          <RiskBandBadge band={p.latestRisk.band} />
                          <span className="text-xs tabular-nums text-ink-muted">{p.latestRisk.score} / 100</span>
                        </span>
                      ) : (
                        <StatusBadge status={p.latestStatus} />
                      )}
                    </Td>
                    <Td>
                      {p.hasOfficerDecision ? (
                        <Badge tone="low">Recorded</Badge>
                      ) : p.latestStatus === 'FAILED' ? (
                        <span className="text-xs text-ink-muted">—</span>
                      ) : (
                        <Badge tone="medium">Pending</Badge>
                      )}
                    </Td>
                    <Td className="tabular-nums">{p.assessmentCount}</Td>
                    <Td className="text-xs text-ink-muted">{formatDateTime(p.lastAssessedAt)}</Td>
                    <Td className="text-right">
                      <div className="inline-flex items-center gap-3 text-xs font-medium">
                        <Link to={`/parcels/${encodeURIComponent(p.parcelId)}`} className="text-brand-700 hover:underline">
                          Parcel
                        </Link>
                        <Link to={`/assessments/${p.latestAssessmentId}`} className="text-ink-soft hover:text-ink hover:underline">
                          Latest assessment
                        </Link>
                      </div>
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
            <div className="border-t border-line px-4 py-2.5 text-xs text-ink-muted">
              Showing {filtered.length} of {parcels.length} parcel{parcels.length === 1 ? '' : 's'} from the 100 most recent assessments.
            </div>
          </>
        )}
      </Card>
    </>
  );
}
