import { useId, useMemo } from 'react';
import { formatPercent } from '../../lib/format';

/**
 * Radial risk gauge driven by the probability the backend returned. The needle angle and the band colour are
 * derived from the same `probability` and the engine's own band thresholds; nothing is computed in the UI.
 *
 * Visual design: this gauge uses pure SVG (no 3D library) to achieve a shaded dashboard-style dial —
 *   · a metallic bezel with a radial bevel gradient,
 *   · an inset face with a soft inner shadow,
 *   · glossy arc segments with a highlight sweep,
 *   · a raised needle with a drop shadow,
 *   · a chromed hub cap,
 *   · a subtle perspective tilt on hover (CSS-only, disabled when the user prefers reduced motion).
 */
export function RiskGauge({ probability, band, mediumMin, highMin }:
  { probability: number | null; band: string | null; mediumMin: number | null; highMin: number | null }) {
  // Namespaced SVG ids so two gauges on the same page never collide on `url(#…)` references.
  const uid = useId().replace(/[^a-zA-Z0-9]/g, '');
  const id = (k: string) => `rg-${uid}-${k}`;

  const size = 240;                      // slightly larger than before to give the shadow room to render
  const cx = size / 2;
  const cy = size / 2 + 18;
  const r = 90;
  const start = 180;
  const end = 360;
  const sweep = end - start;

  const bandColor = band === 'High' ? '#b42318' : band === 'Medium' ? '#b54708' : band === 'Low' ? '#15803d' : '#64748b';
  const p = probability === null ? null : Math.max(0, Math.min(1, probability));
  const angle = p === null ? null : start + p * sweep;

  const polar = (a: number, radius = r): [number, number] => {
    const rad = (a * Math.PI) / 180;
    return [cx + radius * Math.cos(rad), cy + radius * Math.sin(rad)];
  };
  const arc = (a1: number, a2: number, radius = r): string => {
    const [x1, y1] = polar(a1, radius);
    const [x2, y2] = polar(a2, radius);
    const large = a2 - a1 > 180 ? 1 : 0;
    return `M ${x1} ${y1} A ${radius} ${radius} 0 ${large} 1 ${x2} ${y2}`;
  };

  const mMin = mediumMin ?? 0.3;
  const hMin = highMin ?? 0.6;
  const mAng = start + mMin * sweep;
  const hAng = start + hMin * sweep;

  // Needle polygon as a tapered diamond pointing right along the x-axis; we rotate it into position at render.
  // Width exaggerated at the base so the drop shadow reads as volume, not as a thin line.
  const needleLen = r - 10;
  const needlePoints = `0,-4 ${needleLen},0 0,4 -16,0`;

  // Memoise so a probability change doesn't force layout work for the static geometry.
  const bandLabel = useMemo(() => band ?? 'Not available', [band]);

  return (
    <div className="flex flex-col items-center">
      {/* perspective wrapper enables the subtle hover tilt without affecting layout */}
      <div
        className="risk-gauge-3d group w-full max-w-[17rem] [perspective:900px] motion-reduce:[perspective:none]"
        data-testid="risk-gauge"
        aria-label={`Risk band ${bandLabel}, probability ${formatPercent(probability)}`}
        role="img"
      >
        <svg
          viewBox={`0 0 ${size} ${size + 20}`}
          className="h-52 w-full transition-transform duration-300 ease-out will-change-transform group-hover:[transform:rotateX(-8deg)_rotateY(6deg)] motion-reduce:group-hover:transform-none"
          style={{ transformStyle: 'preserve-3d', filter: `drop-shadow(0 6px 10px ${bandColor}22)` }}
        >
          <defs>
            {/* Outer bezel bevel: darker at the rim, catches a highlight near the top. */}
            <radialGradient id={id('bezel')} cx="50%" cy="35%" r="65%">
              <stop offset="0%" stopColor="#ffffff" />
              <stop offset="55%" stopColor="#dde1d7" />
              <stop offset="100%" stopColor="#8a8f84" />
            </radialGradient>
            {/* Dial face: cream in the centre, slightly darker at the perimeter — reads as recessed glass. */}
            <radialGradient id={id('face')} cx="50%" cy="45%" r="70%">
              <stop offset="0%" stopColor="#ffffff" />
              <stop offset="70%" stopColor="#f3f4ef" />
              <stop offset="100%" stopColor="#d8dcd1" />
            </radialGradient>
            {/* Glossy arc gradient — a bright band across the top of each coloured segment. */}
            <linearGradient id={id('gloss')} x1="0%" y1="0%" x2="0%" y2="100%">
              <stop offset="0%" stopColor="#ffffff" stopOpacity="0.55" />
              <stop offset="45%" stopColor="#ffffff" stopOpacity="0.05" />
              <stop offset="100%" stopColor="#000000" stopOpacity="0.15" />
            </linearGradient>
            {/* Needle gradient: darker base → lighter tip, giving the needle its own volume. */}
            <linearGradient id={id('needle')} x1="0%" y1="0%" x2="100%" y2="0%">
              <stop offset="0%" stopColor="#1f2a24" />
              <stop offset="60%" stopColor={bandColor} />
              <stop offset="100%" stopColor="#ffffff" />
            </linearGradient>
            {/* Metallic hub cap. */}
            <radialGradient id={id('hub')} cx="35%" cy="30%" r="80%">
              <stop offset="0%" stopColor="#ffffff" />
              <stop offset="55%" stopColor={bandColor} />
              <stop offset="100%" stopColor="#1f2a24" />
            </radialGradient>
            {/* Soft drop shadow for the needle. */}
            <filter id={id('shadow')} x="-30%" y="-30%" width="160%" height="160%">
              <feGaussianBlur in="SourceAlpha" stdDeviation="2.2" />
              <feOffset dx="0" dy="2.5" result="off" />
              <feComponentTransfer><feFuncA type="linear" slope="0.55" /></feComponentTransfer>
              <feMerge><feMergeNode /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
            {/* Inner shadow for the dial face, so it looks inset. */}
            <filter id={id('inset')} x="-10%" y="-10%" width="120%" height="120%">
              <feGaussianBlur in="SourceAlpha" stdDeviation="3" />
              <feOffset dx="0" dy="2" result="shadow" />
              <feComposite in="shadow" in2="SourceAlpha" operator="arithmetic" k2="-1" k3="1" result="inset" />
              <feColorMatrix in="inset" values="0 0 0 0 0  0 0 0 0 0  0 0 0 0 0  0 0 0 0.35 0" />
              <feMerge><feMergeNode in="SourceGraphic" /><feMergeNode /></feMerge>
            </filter>
          </defs>

          {/* Outer bezel — the "chrome ring" of the gauge. */}
          <circle cx={cx} cy={cy} r={r + 18} fill={`url(#${id('bezel')})`} />
          <circle cx={cx} cy={cy} r={r + 12} fill="#1f2a24" opacity="0.18" />
          {/* Recessed dial face. */}
          <circle cx={cx} cy={cy} r={r + 6} fill={`url(#${id('face')})`} filter={`url(#${id('inset')})`} />

          {/* Coloured band arcs (base colour). */}
          <path d={arc(start, mAng)} stroke="#15803d" strokeWidth={16} fill="none" strokeLinecap="round" />
          <path d={arc(mAng, hAng)} stroke="#b54708" strokeWidth={16} fill="none" />
          <path d={arc(hAng, end)} stroke="#b42318" strokeWidth={16} fill="none" strokeLinecap="round" />
          {/* Gloss highlight sweep laid on top of the arcs so each segment reads as a 3D ribbon. */}
          <path d={arc(start, end)} stroke={`url(#${id('gloss')})`} strokeWidth={16} fill="none" strokeLinecap="round" opacity="0.8" />
          {/* Thin inner rim for depth definition between dial and arc. */}
          <path d={arc(start, end, r - 10)} stroke="#1f2a24" strokeWidth={0.8} fill="none" opacity="0.15" />

          {/* Tick marks (five major) with a faint shadow for depth. */}
          {[0, 0.25, 0.5, 0.75, 1].map((t) => {
            const a = start + t * sweep;
            const [x1, y1] = polar(a, r - 14);
            const [x2, y2] = polar(a, r + 2);
            return (
              <g key={t}>
                <line x1={x1 + 0.6} y1={y1 + 0.6} x2={x2 + 0.6} y2={y2 + 0.6} stroke="#000" strokeWidth={1.4} opacity="0.15" />
                <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#2b332c" strokeWidth={1.4} />
              </g>
            );
          })}

          {/* Needle. The outer group only translates to the pivot; the polygon owns the rotation so the sweep
              animation (which overrides `transform` on the element it is attached to) can't stack on top of a
              rotation from its parent. */}
          {angle !== null && (
            <g transform={`translate(${cx} ${cy})`} filter={`url(#${id('shadow')})`}>
              <polygon
                points={needlePoints}
                fill={`url(#${id('needle')})`}
                stroke="#1f2a24"
                strokeWidth="0.6"
                strokeLinejoin="round"
                transform={`rotate(${angle})`}
              >
                <animateTransform
                  attributeName="transform"
                  type="rotate"
                  from={`${start}`}
                  to={`${angle}`}
                  dur="0.9s"
                  fill="freeze"
                  calcMode="spline"
                  keySplines="0.2 0.8 0.2 1"
                />
              </polygon>
            </g>
          )}

          {/* Hub cap sits above the needle base, hiding its pivot. */}
          <circle cx={cx} cy={cy} r={11} fill={`url(#${id('hub')})`} stroke="#1f2a24" strokeWidth="0.8" />
          <circle cx={cx - 3} cy={cy - 3} r={2.4} fill="#ffffff" opacity="0.7" />

          {/* Digital readout under the dial. */}
          <text x={cx} y={cy + 36} textAnchor="middle" className="fill-ink" fontSize={28} fontWeight={700} style={{ letterSpacing: '-0.5px' }}>
            {formatPercent(probability, 1)}
          </text>
          <text x={cx} y={cy + 54} textAnchor="middle" className="fill-ink-muted" fontSize={11}>
            Estimated default probability
          </text>
        </svg>
      </div>

      <div className="mt-1 flex items-center gap-2 text-sm">
        <span className="font-medium text-ink">Band:</span>
        <span
          className="inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-semibold shadow-sm ring-1"
          style={{
            background: `linear-gradient(180deg, ${bandColor}24, ${bandColor}12)`,
            color: bandColor,
            boxShadow: `inset 0 1px 0 ${bandColor}33, 0 1px 2px ${bandColor}26`,
            // ring via a boxShadow is awkward; use outline-colour style directly:
            ['--tw-ring-color' as string]: `${bandColor}40`,
          } as React.CSSProperties}
        >
          {bandLabel}
        </span>
      </div>
    </div>
  );
}
