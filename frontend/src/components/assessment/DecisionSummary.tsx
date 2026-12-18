import type { DecisionResponse } from '../../api/types';
import { ROLE_LABEL } from '../../lib/access';
import { formatDateTime } from '../../lib/format';
import { KeyValue } from '../ui/PageHeader';
import { DecisionBadge, VerifiedBadge } from './Badges';

export function DecisionSummary({ decision }: { decision: DecisionResponse }) {
  return (
    <div className="space-y-3" data-testid="decision-summary">
      <div className="flex flex-wrap items-center gap-2">
        <DecisionBadge decision={decision.decision} override={decision.override} />
        <VerifiedBadge verified={decision.officerVerified} />
      </div>
      <KeyValue items={[
        ['Recorded by', decision.officerUsername ?? decision.officerId],
        ['Officer role(s)', decision.officerRoles.length ? decision.officerRoles.map((r) => ROLE_LABEL[r] ?? r).join(', ') : '—'],
        ['Recorded at', formatDateTime(decision.decidedAt)],
        ['Officer ID (Keycloak subject)', <code key="o" className="font-mono text-xs">{decision.officerId}</code>],
        ['Comments', decision.comments],
        ['Override reason', decision.overrideReason ?? '—'],
      ]} />
    </div>
  );
}
