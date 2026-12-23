import {
  ArrowRight, BarChart3, Brain, CheckCircle2, Clock, Database, Gauge, Globe2, LineChart, MapPinned,
  ScrollText, ShieldCheck, Sparkles, UsersRound, Zap,
} from 'lucide-react';
import { Link } from 'react-router';
import { Logo } from '../components/layout/Logo';

const FEATURES = [
  {
    icon: MapPinned,
    title: 'Satellite parcel mapping',
    body: 'Draw the farm boundary on a live satellite map. Area is recomputed geodesically so every hectare is accurate.',
  },
  {
    icon: Sparkles,
    title: 'Live agricultural indicators',
    body: 'NDVI vegetation index, rainfall history, irrigation access and nearest-market distance are fetched per parcel.',
  },
  {
    icon: Brain,
    title: 'Explainable AI risk score',
    body: 'A gradient-boosted model returns a risk band with the top SHAP drivers behind every decision.',
  },
  {
    icon: ShieldCheck,
    title: 'Officer in the loop',
    body: 'Loan officers record the final decision. Kshetrapal supports judgement — it never replaces it.',
  },
  {
    icon: BarChart3,
    title: 'Portfolio oversight',
    body: 'Credit managers see portfolio risk distribution, officer decisions and override patterns in one place.',
  },
  {
    icon: ScrollText,
    title: 'Append-only audit trail',
    body: 'Every access, assessment and decision is recorded immutably for compliance review.',
  },
];

const HOW_IT_WORKS = [
  {
    step: '01',
    icon: MapPinned,
    title: 'Mark the farm',
    body: 'The loan officer draws the parcel boundary on a satellite map. Area is computed in square metres and validated against the farmer\'s records.',
  },
  {
    step: '02',
    icon: Database,
    title: 'Pull live indicators',
    body: 'The engine queries NDVI, rainfall, irrigation and market-distance data for the parcel\'s exact geometry.',
  },
  {
    step: '03',
    icon: Brain,
    title: 'Score + explain',
    body: 'A calibrated model emits a risk band (Low / Medium / High) with the top SHAP drivers — the reasons behind the score.',
  },
  {
    step: '04',
    icon: CheckCircle2,
    title: 'Officer decides',
    body: 'The officer reviews the estimate and reasons, then records the human decision. Overrides are tracked.',
  },
];

const STATS = [
  { label: 'Minutes per assessment', value: '~2', hint: 'vs. days for a manual field visit' },
  { label: 'Agricultural indicators per farm', value: '12+', hint: 'NDVI, rainfall, irrigation, markets and more' },
  { label: 'Explainability', value: '100%', hint: 'Every score ships with its top SHAP drivers' },
  { label: 'Audit coverage', value: 'Every action', hint: 'Append-only log for regulators' },
];

const AUDIENCE = [
  { icon: UsersRound, role: 'Loan officer', line: 'Register farms, run assessments, record decisions on the ground.' },
  { icon: LineChart, role: 'Credit manager', line: 'Review portfolio risk, officer decisions and override patterns.' },
  { icon: Gauge, role: 'Risk analyst', line: 'Inspect indicators, SHAP drivers and model behaviour per assessment.' },
  { icon: ShieldCheck, role: 'Administrator', line: 'Manage parcels, audit the full log, govern model operations.' },
];

export function LandingPage() {
  return (
    <main className="min-h-screen bg-brand-900 text-white">
      <style>{`
        @keyframes float-slow { 0%, 100% { transform: translate(0,0); } 50% { transform: translate(14px,-18px); } }
        @keyframes float-slower { 0%, 100% { transform: translate(0,0); } 50% { transform: translate(-16px,20px); } }
        @keyframes pulse-ring { 0% { opacity: .55; transform: scale(.95); } 70% { opacity: 0; transform: scale(1.4); } 100% { opacity: 0; transform: scale(1.4); } }
        @keyframes rise { from { opacity: 0; transform: translateY(16px); } to { opacity: 1; transform: translateY(0); } }
        .rise { animation: rise .7s ease-out both; }
        .rise-200 { animation: rise .7s .12s ease-out both; }
        .rise-400 { animation: rise .7s .24s ease-out both; }
        .rise-600 { animation: rise .7s .36s ease-out both; }
        .float-slow { animation: float-slow 12s ease-in-out infinite; }
        .float-slower { animation: float-slower 16s ease-in-out infinite; }
        .pulse-ring { animation: pulse-ring 2.8s ease-out infinite; }
      `}</style>

      {/* Nav */}
      <header className="relative z-20 border-b border-white/5">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <Logo />
          <div className="flex items-center gap-4">
            <div className="hidden text-right text-xs leading-tight text-brand-100/70 sm:block">
              <div className="font-semibold text-white/90">Government of India</div>
              <div>Ministry of Agriculture &amp; Farmers Welfare</div>
            </div>
            <Link
              to="/login"
              className="inline-flex items-center gap-1.5 rounded-lg border border-white/15 bg-white/5 px-4 py-2 text-sm font-medium text-white transition hover:bg-white/10"
            >
              Sign in
            </Link>
          </div>
        </div>
      </header>

      {/* Tricolour */}
      <div className="flex h-1.5 w-full">
        <div className="flex-1 bg-[#ff9933]" />
        <div className="flex-1 bg-white" />
        <div className="flex-1 bg-[#138808]" />
      </div>

      {/* Hero */}
      <section className="relative overflow-hidden">
        {/* Animated background blobs */}
        <div className="pointer-events-none absolute -top-24 -left-24 size-96 rounded-full bg-emerald-500/20 blur-3xl float-slow" aria-hidden />
        <div className="pointer-events-none absolute top-20 right-0 size-96 rounded-full bg-[#138808]/25 blur-3xl float-slower" aria-hidden />
        <div className="pointer-events-none absolute bottom-0 left-1/3 size-80 rounded-full bg-[#ff9933]/10 blur-3xl float-slow" aria-hidden />

        <div className="relative mx-auto grid max-w-6xl gap-12 px-6 pt-20 pb-20 lg:grid-cols-[1.1fr_0.9fr] lg:items-center">
          <div>
            <div className="rise mb-4 inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3 py-1 text-xs uppercase tracking-wide text-brand-100/80">
              <ShieldCheck className="size-3.5" aria-hidden />
              Decision support · For authorised use only
            </div>
            <h1 className="rise-200 text-4xl font-semibold leading-tight tracking-tight sm:text-5xl md:text-6xl">
              Farm Credit Risk <span className="bg-gradient-to-r from-emerald-300 via-emerald-200 to-emerald-400 bg-clip-text text-transparent">Intelligence</span>
            </h1>
            <p className="rise-400 mt-5 max-w-xl text-lg text-brand-100/80 sm:text-xl">
              Explainable, satellite-driven risk estimates for every agricultural loan application —
              so officers make faster, fairer decisions and farmers get a straight answer.
            </p>
            <div className="rise-600 mt-8 flex flex-wrap items-center gap-3">
              <Link
                to="/login"
                className="group inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-6 py-3 text-sm font-semibold text-white shadow-lg shadow-emerald-500/20 ring-1 ring-emerald-400/40 transition hover:bg-emerald-400"
              >
                Sign in to continue
                <ArrowRight className="size-4 transition group-hover:translate-x-0.5" />
              </Link>
              <a
                href="#how"
                className="inline-flex items-center gap-2 rounded-xl border border-white/15 bg-white/5 px-6 py-3 text-sm font-semibold text-white transition hover:bg-white/10"
              >
                How it works
              </a>
            </div>

            <div className="rise-600 mt-10 grid grid-cols-2 gap-4 sm:grid-cols-4">
              {STATS.map((s) => (
                <div key={s.label} className="rounded-xl border border-white/10 bg-white/[0.03] p-3">
                  <div className="text-2xl font-semibold text-white">{s.value}</div>
                  <div className="mt-0.5 text-[11px] font-medium uppercase tracking-wide text-emerald-300/80">{s.label}</div>
                  <div className="mt-1 text-xs text-brand-100/60">{s.hint}</div>
                </div>
              ))}
            </div>
          </div>

          {/* Hero visual: stylised risk gauge + pulse */}
          <div className="rise-400 relative flex items-center justify-center">
            <div className="relative aspect-square w-full max-w-sm">
              <div className="pulse-ring absolute inset-0 rounded-full border border-emerald-400/60" />
              <div className="pulse-ring absolute inset-6 rounded-full border border-emerald-400/50" style={{ animationDelay: '0.9s' }} />
              <div className="absolute inset-10 rounded-full border border-white/10 bg-white/[0.03] backdrop-blur-sm" />
              <div className="absolute inset-16 rounded-full bg-gradient-to-br from-emerald-500/30 via-emerald-400/10 to-transparent" />
              <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                <Gauge className="size-10 text-emerald-300" aria-hidden />
                <div className="mt-4 text-5xl font-semibold tracking-tight text-white">0.17</div>
                <div className="mt-1 text-xs uppercase tracking-widest text-emerald-200/90">Low risk · 92% confidence</div>
                <div className="mt-6 flex items-center gap-1.5 text-[11px] text-brand-100/70">
                  <Zap className="size-3 text-emerald-300" />
                  NDVI · Rainfall · Irrigation
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Mission strip */}
      <section className="border-y border-white/5 bg-white/[0.02]">
        <div className="mx-auto max-w-6xl px-6 py-10">
          <div className="grid gap-8 lg:grid-cols-3">
            <div>
              <div className="mb-2 inline-flex items-center gap-2 text-xs uppercase tracking-wider text-emerald-300">
                <Globe2 className="size-3.5" /> Our mission
              </div>
              <h2 className="text-xl font-semibold text-white">Make agricultural credit transparent, fast and fair.</h2>
            </div>
            <p className="text-sm leading-relaxed text-brand-100/75 lg:col-span-2">
              Agricultural lending in India moves slowly because officers weigh satellite, weather, irrigation
              and market signals by hand, and the reasoning rarely reaches the farmer. Kshetrapal brings every
              signal into one guided workflow and explains the risk score in the officer&apos;s own language — so
              the decision is quicker, the audit is cleaner, and the farmer gets a reason either way.
            </p>
          </div>
        </div>
      </section>

      {/* How it works */}
      <section id="how" className="mx-auto max-w-6xl px-6 py-20">
        <div className="mb-10 max-w-2xl">
          <div className="mb-2 inline-flex items-center gap-2 text-xs uppercase tracking-wider text-emerald-300">
            <Clock className="size-3.5" /> How it works
          </div>
          <h2 className="text-3xl font-semibold tracking-tight">Four stages, one assessment.</h2>
          <p className="mt-2 text-sm text-brand-100/70">
            Register the farm, pull the data, score it, then decide. Each stage is reviewable and reversible.
          </p>
        </div>
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-4">
          {HOW_IT_WORKS.map(({ step, icon: Icon, title, body }) => (
            <div key={step} className="group relative overflow-hidden rounded-2xl border border-white/10 bg-white/[0.03] p-5 transition hover:border-emerald-400/30 hover:bg-white/[0.06]">
              <div className="absolute right-4 top-4 text-5xl font-bold text-white/5 transition group-hover:text-emerald-400/10">{step}</div>
              <div className="relative">
                <div className="mb-4 inline-flex size-10 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-300">
                  <Icon className="size-5" aria-hidden />
                </div>
                <h3 className="text-base font-semibold text-white">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-brand-100/75">{body}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Features */}
      <section className="border-t border-white/5 bg-white/[0.02]">
        <div className="mx-auto max-w-6xl px-6 py-20">
          <div className="mb-10 max-w-2xl">
            <div className="mb-2 inline-flex items-center gap-2 text-xs uppercase tracking-wider text-emerald-300">
              <Sparkles className="size-3.5" /> What&apos;s inside
            </div>
            <h2 className="text-3xl font-semibold tracking-tight">Built for the whole credit workflow.</h2>
            <p className="mt-2 text-sm text-brand-100/70">
              From the field assessment to the audit trail — every step is covered and connected.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {FEATURES.map(({ icon: Icon, title, body }) => (
              <div
                key={title}
                className="rounded-2xl border border-white/10 bg-white/[0.04] p-5 transition hover:border-emerald-400/30 hover:bg-white/[0.07]"
              >
                <div className="mb-3 inline-flex size-9 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-300">
                  <Icon className="size-5" aria-hidden />
                </div>
                <h3 className="text-base font-semibold text-white">{title}</h3>
                <p className="mt-1.5 text-sm leading-relaxed text-brand-100/75">{body}</p>
              </div>
            ))}
          </div>
        </div>
      </section>

      {/* Who it's for */}
      <section className="mx-auto max-w-6xl px-6 py-20">
        <div className="mb-10 max-w-2xl">
          <div className="mb-2 inline-flex items-center gap-2 text-xs uppercase tracking-wider text-emerald-300">
            <UsersRound className="size-3.5" /> Who it&apos;s for
          </div>
          <h2 className="text-3xl font-semibold tracking-tight">Four roles, one shared workspace.</h2>
          <p className="mt-2 text-sm text-brand-100/70">
            Everyone sees exactly what they need — no more, no less.
          </p>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          {AUDIENCE.map(({ icon: Icon, role, line }) => (
            <div key={role} className="flex items-start gap-4 rounded-2xl border border-white/10 bg-white/[0.03] p-5">
              <div className="mt-0.5 inline-flex size-10 shrink-0 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-300">
                <Icon className="size-5" aria-hidden />
              </div>
              <div>
                <h3 className="text-base font-semibold text-white">{role}</h3>
                <p className="mt-1 text-sm text-brand-100/75">{line}</p>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* CTA */}
      <section className="border-t border-white/5 bg-gradient-to-br from-emerald-900/40 to-brand-900">
        <div className="mx-auto max-w-4xl px-6 py-16 text-center">
          <h2 className="text-3xl font-semibold tracking-tight sm:text-4xl">Ready to see a decision in two minutes?</h2>
          <p className="mx-auto mt-3 max-w-xl text-sm text-brand-100/75">
            Sign in to the Kshetrapal workspace and walk through a parcel assessment end-to-end.
          </p>
          <div className="mt-6">
            <Link
              to="/login"
              className="group inline-flex items-center gap-2 rounded-xl bg-emerald-500 px-7 py-3.5 text-sm font-semibold text-white shadow-lg shadow-emerald-500/30 ring-1 ring-emerald-400/50 transition hover:bg-emerald-400"
            >
              Sign in to Kshetrapal
              <ArrowRight className="size-4 transition group-hover:translate-x-0.5" />
            </Link>
          </div>
        </div>
      </section>

      {/* Footer */}
      <footer className="border-t border-white/5 bg-brand-900/80">
        <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-2 px-6 py-5 text-xs text-brand-100/60 sm:flex-row">
          <div>Decision support only. Kshetrapal never approves or rejects a loan.</div>
          <div>Government of India · Ministry of Agriculture &amp; Farmers Welfare</div>
        </div>
      </footer>
    </main>
  );
}
