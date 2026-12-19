export function Logo({ compact = false }: { compact?: boolean }) {
  return (
    <div className="flex items-center gap-2.5">
      <svg viewBox="0 0 32 32" className="size-8 shrink-0" aria-hidden>
        <rect width="32" height="32" rx="8" fill="#bbf7d0" fillOpacity="0.14" />
        <path d="M9 21c0-6 4-10 13-11-1 8-5 12-11 12" fill="none" stroke="#bbf7d0" strokeWidth="2.4" strokeLinecap="round" />
        <path d="M9 23l6-6" stroke="#bbf7d0" strokeWidth="2.4" strokeLinecap="round" />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className="text-[15px] font-semibold tracking-wide text-white">Kshetrapal</div>
          <div className="text-[11px] text-brand-200/80">Farm Credit Risk Intelligence</div>
        </div>
      )}
    </div>
  );
}
