/**
 * Government-of-India emblem used throughout the app.
 *
 * Uses the Ashoka Chakra (the dharma wheel from the national flag) as an SVG, together with the
 * department line "Government of India · Ministry of Agriculture & Farmers Welfare · Decision
 * Support System". This is deliberately NOT the State Emblem of India (the four lions): that
 * emblem is legally restricted by the State Emblem of India (Prohibition of Improper Use) Act 2005,
 * and Kshetrapal is a decision-support tool, not an official government issuance.
 */
import { cx } from '../ui/cx';

interface Props {
  size?: number;
  tone?: 'navy' | 'saffron' | 'white';
  withText?: boolean;
  compact?: boolean;
  className?: string;
}

export function GovtEmblem({ size = 40, tone = 'navy', withText = true, compact = false, className }: Props) {
  const color =
    tone === 'saffron' ? '#ff9933' :
    tone === 'white' ? '#ffffff' :
    '#0b2b5c';

  return (
    <div className={cx('flex items-center gap-3', className)}>
      <AshokaChakra size={size} color={color} />
      {withText && (
        <div className="leading-tight">
          <div className={cx('font-serif font-semibold tracking-wide',
            compact ? 'text-[13px]' : 'text-[15px]')}
            style={{ color }}>
            Government of India
          </div>
          {!compact && (
            <>
              <div className="text-[11px] text-ink-muted">Ministry of Agriculture &amp; Farmers Welfare</div>
              <div className="text-[10px] text-ink-muted">Decision Support System · Kshetrapal</div>
            </>
          )}
        </div>
      )}
    </div>
  );
}

/**
 * Ashoka Chakra: a 24-spoke dharma wheel. The spokes are drawn from the centre; the inner and outer
 * rings use the same stroke colour. Pure SVG, no raster, scales cleanly for print.
 */
export function AshokaChakra({ size = 40, color = '#0b2b5c' }: { size?: number; color?: string }) {
  const r = 18;
  const spokes = Array.from({ length: 24 }, (_, i) => (i * 360) / 24);
  return (
    <svg
      width={size}
      height={size}
      viewBox="-20 -20 40 40"
      aria-label="Ashoka Chakra"
      role="img"
      className="shrink-0"
    >
      <circle r={r} fill="none" stroke={color} strokeWidth={1.6} />
      <circle r={r - 2.4} fill="none" stroke={color} strokeWidth={0.5} />
      <circle r={2.2} fill={color} />
      {spokes.map((angle) => (
        <line
          key={angle}
          x1={0}
          y1={0}
          x2={0}
          y2={-(r - 0.6)}
          stroke={color}
          strokeWidth={0.8}
          transform={`rotate(${angle})`}
        />
      ))}
      {/* 24 small dots at the spoke tips, which is the visual hint of the real chakra */}
      {spokes.map((angle) => (
        <circle
          key={`t-${angle}`}
          r={0.9}
          fill={color}
          transform={`rotate(${angle}) translate(0 -${r - 1})`}
        />
      ))}
    </svg>
  );
}

/**
 * Flag-style tricolour strip used as a slim accent band at the top of print pages and the dashboard.
 * Three equal horizontal bands: saffron, white (with chakra), green.
 */
export function TricolourStrip({ height = 12 }: { height?: number }) {
  return (
    <div
      role="img"
      aria-label="Tricolour accent"
      className="flex w-full overflow-hidden rounded-sm"
      style={{ height }}
    >
      <div className="flex-1" style={{ background: '#ff9933' }} />
      <div className="relative flex-1 bg-white">
        <div className="absolute left-1/2 top-1/2 -translate-x-1/2 -translate-y-1/2">
          <AshokaChakra size={height - 2} color="#0b2b5c" />
        </div>
      </div>
      <div className="flex-1" style={{ background: '#128807' }} />
    </div>
  );
}
