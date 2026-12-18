import { formatPercent } from '../../lib/format';

/**
 * Radial risk gauge driven by the probability the backend returned. The needle angle and the band colour are
 * derived from the same `probability` and the engine's own band thresholds; nothing is computed in the UI.
 */
export function RiskGauge({ probability, band, mediumMin, highMin }:
  { probability: number | null; band: string | null; mediumMin: number | null; highMin: number | null }) {
  const size = 220;
  const cx = size / 2;
  const cy = size / 2 + 20;
  const r = 86;
  const start = 180;
  const end = 360;
  const sweep = end - start;

  const bandColor = band === 'High' ? '#b42318' : band === 'Medium' ? '#b54708' : band === 'Low' ? '#15803d' : '#64748b';
  const p = probability === null ? null : Math.max(0, Math.min(1, probability));
  const angle = p === null ? null : start + p * sweep;

  function polar(a: number, radius = r): [number, number] {
    const rad = (a * Math.PI) / 180;
    return [cx + radius * Math.cos(rad), cy + radius * Math.sin(rad)];
  }
  function arc(a1: number, a2: number, radius = r): string {
    const [x1, y1] = polar(a1, radius);
    const [x2, y2] = polar(a2, radius);
    const large = a2 - a1 > 180 ? 1 : 0;
    return `M ${x1} ${y1} A ${radius} ${radius} 0 ${large} 1 ${x2} ${y2}`;
  }
  const mMin = mediumMin ?? 0.3;
  const hMin = highMin ?? 0.6;
  const mAng = start + mMin * sweep;
  const hAng = start + hMin * sweep;

  return (
    <div className="flex flex-col items-center">
      <svg viewBox={`0 0 ${size} ${size + 20}`} role="img" aria-label={`Risk band ${band ?? 'unknown'}, probability ${formatPercent(probability)}`}
        className="h-48 w-full max-w-[16rem]">
        <path d={arc(start, mAng)} stroke="#15803d" strokeWidth={14} fill="none" strokeLinecap="round" opacity={0.85} />
        <path d={arc(mAng, hAng)} stroke="#b54708" strokeWidth={14} fill="none" opacity={0.85} />
        <path d={arc(hAng, end)} stroke="#b42318" strokeWidth={14} fill="none" strokeLinecap="round" opacity={0.85} />
        <path d={arc(start, end)} stroke="currentColor" strokeWidth={0.6} fill="none" className="text-ink-muted/30" />
        {[0, 0.25, 0.5, 0.75, 1].map((t) => {
          const a = start + t * sweep;
          const [x1, y1] = polar(a, r - 10);
          const [x2, y2] = polar(a, r + 10);
          return <line key={t} x1={x1} y1={y1} x2={x2} y2={y2} stroke="currentColor" strokeWidth={1} className="text-ink-muted/40" />;
        })}
        {angle !== null && (
          <g>
            <line x1={cx} y1={cy} x2={polar(angle, r - 8)[0]} y2={polar(angle, r - 8)[1]}
              stroke={bandColor} strokeWidth={3} strokeLinecap="round" />
            <circle cx={cx} cy={cy} r={6} fill={bandColor} />
          </g>
        )}
        <text x={cx} y={cy + 32} textAnchor="middle" className="fill-ink" fontSize={28} fontWeight={600}>
          {formatPercent(probability, 1)}
        </text>
        <text x={cx} y={cy + 52} textAnchor="middle" className="fill-ink-muted" fontSize={11}>
          Estimated default probability
        </text>
      </svg>
      <div className="mt-1 flex items-center gap-2 text-sm">
        <span className="font-medium text-ink">Band:</span>
        <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs font-semibold"
          style={{ backgroundColor: bandColor + '1a', color: bandColor }}>
          {band ?? 'Not available'}
        </span>
      </div>
    </div>
  );
}
