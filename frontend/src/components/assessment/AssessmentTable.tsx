import { Link } from 'react-router';
import type { AssessmentSummary } from '../../api/types';
import { formatDateTime, formatPercent, shortId } from '../../lib/format';
import { Badge } from '../ui/Badge';
import { Table, Td, Th } from '../ui/Table';
import { RiskBandBadge, StatusBadge } from './Badges';

export function AssessmentTable({ items, caption = 'Assessments' }: { items: AssessmentSummary[]; caption?: string }) {
  return (
    <Table caption={caption}>
      <thead>
        <tr><Th>Assessment</Th><Th>Parcel</Th><Th>Status</Th><Th>Risk band</Th><Th className="text-right">Score</Th><Th className="text-right">Probability</Th><Th>Decision</Th><Th>Created</Th></tr>
      </thead>
      <tbody>
        {items.map((a) => (
          <tr key={a.assessmentId} className="hover:bg-brand-50/40">
            <Td><Link to={`/assessments/${a.assessmentId}`} className="font-mono text-xs font-medium text-brand-700 underline-offset-2 hover:underline">{shortId(a.assessmentId)}</Link></Td>
            <Td><Link to={`/parcels/${encodeURIComponent(a.parcelId)}`} className="text-ink hover:underline">{a.parcelId}</Link></Td>
            <Td><StatusBadge status={a.status} /></Td>
            <Td>{a.status === 'COMPLETED' && a.risk ? <RiskBandBadge band={a.risk.band} /> : <span className="text-xs text-ink-muted">No score</span>}</Td>
            <Td className="text-right tabular-nums">{a.status === 'COMPLETED' && a.risk ? a.risk.score : '—'}</Td>
            <Td className="text-right tabular-nums">{a.status === 'COMPLETED' && a.risk ? formatPercent(a.risk.probability) : '—'}</Td>
            <Td>{a.hasOfficerDecision ? <Badge tone="brand">Recorded</Badge> : a.status === 'FAILED' ? <span className="text-xs text-ink-muted">Not decidable</span> : <Badge tone="outline">Pending</Badge>}</Td>
            <Td className="whitespace-nowrap text-xs">{formatDateTime(a.createdAt)}</Td>
          </tr>
        ))}
      </tbody>
    </Table>
  );
}
