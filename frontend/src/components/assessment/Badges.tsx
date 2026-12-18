import { CheckCircle2, CircleAlert, CircleDashed, ShieldCheck, ShieldQuestion } from 'lucide-react';
import type { AssessmentStatus, DecisionType, RiskBand } from '../../api/types';
import { humanize } from '../../lib/format';
import { Badge, type Tone } from '../ui/Badge';

export function StatusBadge({ status }: { status: AssessmentStatus }) {
  if (status === 'COMPLETED') return <Badge tone="brand" icon={<CheckCircle2 className="size-3" aria-hidden />}>Completed</Badge>;
  if (status === 'PARTIALLY_AVAILABLE') return <Badge tone="medium" icon={<CircleDashed className="size-3" aria-hidden />}>Partial · no score</Badge>;
  return <Badge tone="high" icon={<CircleAlert className="size-3" aria-hidden />}>Failed · no score</Badge>;
}

const bandTone: Record<RiskBand, Tone> = { Low: 'low', Medium: 'medium', High: 'high' };

export function RiskBandBadge({ band }: { band: RiskBand | string | null | undefined }) {
  if (!band) return <span className="text-sm text-ink-muted">No score</span>;
  return <Badge tone={bandTone[band as RiskBand] ?? 'neutral'}>{band} risk</Badge>;
}

export function DecisionBadge({ decision, override }: { decision: DecisionType; override?: boolean }) {
  return (
    <span className="inline-flex items-center gap-1">
      <Badge tone="outline">{humanize(decision)}</Badge>
      {override && <Badge tone="medium" title="Decision differs from the risk estimate">Override</Badge>}
    </span>
  );
}

export function VerifiedBadge({ verified }: { verified: boolean }) {
  return verified
    ? <Badge tone="low" icon={<ShieldCheck className="size-3" aria-hidden />}>Verified identity</Badge>
    : <Badge tone="neutral" icon={<ShieldQuestion className="size-3" aria-hidden />} title="Recorded before authentication existed (Phase 6)">Unverified (pre-auth)</Badge>;
}
