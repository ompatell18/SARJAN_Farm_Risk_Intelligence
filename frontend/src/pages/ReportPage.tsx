/**
 * Printable per-audience decision report.
 *
 * Opens outside the app shell (no sidebar, no header), so Save-as-PDF produces a clean A4 page.
 * Numbers, names, officer identity, timestamps and the decision come from the assessment payload
 * the backend already stores; the LLM writes only the body prose, which arrives split into four
 * sections (Executive summary, Assessment findings, Decision rationale, Next steps).
 *
 * Route: /assessments/:assessmentId/report/:audience?lang=en|hi|gu|mr
 */
import { ArrowLeft, Printer } from 'lucide-react';
import { useEffect, useMemo, useState } from 'react';
import { useParams, useSearchParams } from 'react-router';
import { ApiError, friendlyMessage } from '../api/errors';
import {
  AUDIENCE_DESCRIPTION,
  AUDIENCE_LABEL,
  FARMER_LETTER_LANGUAGES,
  LANGUAGE_LABEL,
  REPORT_AUDIENCES,
  type FarmerLetterLanguage,
  type ReportAudience,
} from '../api/narrative';
import { useAssessment, useCurrentUser, useDecisionReport } from '../api/queries';
import { AshokaChakra, GovtEmblem, TricolourStrip } from '../components/layout/GovtEmblem';
import { Button, ButtonLink } from '../components/ui/Button';
import { Alert, ErrorState, Spinner } from '../components/ui/Feedback';
import { formatDateTime, formatInr, humanize, shortId } from '../lib/format';
import { readEngineResult } from '../lib/engine';

const REPORT_TITLE: Record<ReportAudience, string> = {
  officer: 'Internal Credit Memorandum',
  farmer: 'Decision Explanation Letter',
  bank: 'Inter-Institution Decision Statement',
};

function isReportAudience(v: unknown): v is ReportAudience {
  return typeof v === 'string' && (REPORT_AUDIENCES as readonly string[]).includes(v);
}

function parseLanguage(raw: string | null | undefined): FarmerLetterLanguage {
  const list: readonly string[] = FARMER_LETTER_LANGUAGES;
  if (raw && list.includes(raw)) return raw as FarmerLetterLanguage;
  return 'en';
}

interface Section { heading: string; body: string }

function parseReport(text: string): Section[] {
  // Split on lines that begin with "## ". Anything before the first header is prepended as an
  // unnamed "" section (usually empty).
  const lines = text.split(/\r?\n/);
  const sections: Section[] = [];
  let current: Section | null = null;
  for (const line of lines) {
    const match = /^##\s+(.+?)\s*$/.exec(line);
    if (match) {
      if (current) sections.push(current);
      current = { heading: match[1] ?? '', body: '' };
    } else if (current) {
      current.body += line + '\n';
    }
  }
  if (current) sections.push(current);
  return sections.map((s) => ({ heading: s.heading, body: s.body.trim() }));
}

function renderBody(text: string) {
  // Preserve bullet points ("- " and "* " at line start) as a real list; everything else is a
  // paragraph. Keeps the LLM's formatting faithful without a full markdown dependency.
  const paragraphs: Array<{ kind: 'p' | 'ul'; items: string[] }> = [];
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trimEnd();
    if (!line.trim()) continue;
    const bullet = /^\s*[-*]\s+(.+)$/.exec(line);
    if (bullet) {
      const last = paragraphs[paragraphs.length - 1];
      const item = bullet[1] ?? '';
      if (last && last.kind === 'ul') last.items.push(item);
      else paragraphs.push({ kind: 'ul', items: [item] });
    } else {
      paragraphs.push({ kind: 'p', items: [line] });
    }
  }
  return paragraphs.map((p, i) => p.kind === 'ul' ? (
    <ul key={i} className="my-2 ml-5 list-disc space-y-1">
      {p.items.map((it, j) => <li key={j}>{it}</li>)}
    </ul>
  ) : (
    <p key={i} className="my-2 leading-relaxed">{p.items[0]}</p>
  ));
}

export function ReportPage() {
  const params = useParams();
  const assessmentId: string = params.assessmentId ?? '';
  const audience: string = params.audience ?? 'officer';
  const [searchParams] = useSearchParams();
  const language = parseLanguage(searchParams.get('lang'));
  const q = useAssessment(assessmentId);
  const me = useCurrentUser();
  const report = useDecisionReport();
  const [generated, setGenerated] = useState<string | null>(null);

  const validAudience: ReportAudience = isReportAudience(audience) ? audience : 'officer';
  const sections = useMemo(() => generated ? parseReport(generated) : [], [generated]);

  useEffect(() => {
    if (q.data && q.data.officerDecision && !generated && !report.isPending && !report.isError) {
      report.mutate(
        {
          assessment: q.data as unknown as Record<string, unknown>,
          decision: q.data.officerDecision as unknown as Record<string, unknown>,
          audience: validAudience,
          language,
        },
        { onSuccess: (r) => setGenerated(r.text) },
      );
    }
  }, [q.data, validAudience, language, generated, report]);

  if (q.isPending) return <div className="p-10"><Spinner label="Loading assessment…" /></div>;
  if (q.isError) return <div className="mx-auto max-w-xl p-10"><ErrorState error={q.error} onRetry={() => void q.refetch()} /></div>;
  const a = q.data;

  if (!a.officerDecision) {
    return (
      <div className="mx-auto max-w-xl p-10 space-y-4">
        <Alert tone="warning" title="No decision has been recorded yet">
          A report can be generated only after a loan officer records the decision for this assessment.
        </Alert>
        <ButtonLink to={`/assessments/${assessmentId}`} icon={<ArrowLeft className="size-4" />}>Back to assessment</ButtonLink>
      </div>
    );
  }

  const decision = a.officerDecision;
  const view = readEngineResult(a.result);
  const loanAmount = Number(view.loanTerms?.loan_amount_inr ?? 0);
  const generatedAt = new Date();
  const reportId = `Kshetrapal/${shortId(a.assessmentId).toUpperCase()}/${validAudience.toUpperCase()}/${generatedAt.getFullYear()}`;
  const reportErr = report.error instanceof ApiError ? report.error : null;

  return (
    <div className="min-h-screen bg-surface p-4 print:bg-white print:p-0">
      {/* ── Toolbar (screen only) ────────────────────────────────────── */}
      <div className="mx-auto mb-4 flex max-w-[210mm] flex-wrap items-center justify-between gap-3 print:hidden">
        <ButtonLink to={`/assessments/${assessmentId}`} variant="secondary" size="sm" icon={<ArrowLeft className="size-4" />}>
          Back to assessment
        </ButtonLink>
        <div className="flex items-center gap-2 text-xs text-ink-muted">
          <span>Audience: <strong className="text-ink">{AUDIENCE_LABEL[validAudience]}</strong></span>
          {validAudience === 'farmer' && (
            <span>· Language: <strong className="text-ink">{LANGUAGE_LABEL[language]}</strong></span>
          )}
        </div>
        <Button
          size="sm"
          icon={<Printer className="size-4" />}
          onClick={() => window.print()}
          disabled={!generated}
        >
          Print / Save as PDF
        </Button>
      </div>

      {/* ── Printable page ───────────────────────────────────────────── */}
      <article
        data-testid="report-page"
        className="relative mx-auto flex max-w-[210mm] flex-col gap-5 bg-white px-10 py-8 shadow-sm ring-1 ring-line print:max-w-none print:shadow-none print:ring-0"
        style={{ minHeight: '297mm' }}
      >
        <TricolourStrip height={10} />

        <header className="flex items-start justify-between gap-6">
          <GovtEmblem size={56} />
          <div className="text-right">
            <div className="text-[11px] uppercase tracking-wider text-ink-muted">Report ID</div>
            <div className="font-mono text-sm text-ink">{reportId}</div>
            <div className="mt-1 text-[11px] uppercase tracking-wider text-ink-muted">Generated</div>
            <div className="text-xs text-ink">{formatDateTime(generatedAt.toISOString())}</div>
          </div>
        </header>

        <div className="border-y border-line py-3 text-center">
          <h1 className="font-serif text-xl font-semibold text-ink">{REPORT_TITLE[validAudience]}</h1>
          <p className="mt-0.5 text-xs text-ink-muted">
            Agricultural Credit Risk Assessment · Decision Support Document
          </p>
        </div>

        {/* ── Metadata grid ──────────────────────────────────────────── */}
        <section className="grid grid-cols-2 gap-x-6 gap-y-2 text-xs sm:grid-cols-3">
          <Meta label="Assessment ID" value={<code className="font-mono">{a.assessmentId}</code>} />
          <Meta label="Parcel ID" value={a.parcelId} />
          <Meta label="Loan application" value={a.applicationId ? <code className="font-mono">{shortId(a.applicationId)}</code> : '—'} />
          <Meta label="Status" value={humanize(a.status)} />
          <Meta label="Risk band" value={a.risk?.band ?? 'No score'} />
          <Meta label="Proposed loan amount" value={loanAmount > 0 ? formatInr(loanAmount) : '—'} />
        </section>

        {/* ── Decision summary ──────────────────────────────────────── */}
        <section className="rounded-lg border-2 border-ink/80 bg-surface/60 p-4">
          <div className="text-[11px] uppercase tracking-wider text-ink-muted">Officer decision</div>
          <div className="mt-1 flex flex-wrap items-baseline gap-3">
            <span className="text-2xl font-semibold text-ink">{humanize(decision.decision)}</span>
            {decision.override && (
              <span className="rounded border border-risk-high px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-risk-high">
                Override
              </span>
            )}
          </div>
          <div className="mt-2 grid gap-1 text-xs text-ink-soft sm:grid-cols-2">
            <div><span className="text-ink-muted">Recorded by:</span> <strong className="text-ink">{decision.officerUsername ?? decision.officerId}</strong></div>
            <div><span className="text-ink-muted">Role:</span> {decision.officerRoles?.join(', ') ?? '—'}</div>
            <div><span className="text-ink-muted">Recorded at:</span> {formatDateTime(decision.decidedAt)}</div>
            <div><span className="text-ink-muted">Decision ID:</span> <code className="font-mono text-[11px]">{decision.decisionId}</code></div>
          </div>
          {decision.comments && (
            <div className="mt-3 rounded border border-line bg-white p-2 text-xs">
              <div className="font-medium text-ink-muted">Officer's comments</div>
              <p className="whitespace-pre-wrap text-ink">{decision.comments}</p>
            </div>
          )}
          {decision.overrideReason && (
            <div className="mt-2 rounded border border-risk-high/30 bg-risk-high-bg/30 p-2 text-xs">
              <div className="font-medium text-risk-high">Override justification</div>
              <p className="whitespace-pre-wrap text-ink">{decision.overrideReason}</p>
            </div>
          )}
        </section>

        {/* ── AI body ─────────────────────────────────────────────────── */}
        <section data-testid="report-body" className="text-sm text-ink">
          {report.isPending && !generated && <Spinner label="Drafting report…" />}
          {reportErr && (
            <Alert tone={reportErr.status === 503 ? 'warning' : 'error'} title="Could not generate the report body">
              {friendlyMessage(reportErr)}
            </Alert>
          )}
          {sections.map((s) => (
            <div key={s.heading} className="mt-4 first:mt-0">
              <h2 className="mb-1 border-b border-line pb-1 font-serif text-base font-semibold text-ink">{s.heading}</h2>
              {renderBody(s.body)}
            </div>
          ))}
        </section>

        <div className="flex-1" />

        {/* ── Signature + stamp block ────────────────────────────────── */}
        <section className="mt-8 grid grid-cols-3 items-end gap-6">
          <div>
            <div className="h-10 border-b border-ink" />
            <div className="mt-1 text-[11px] text-ink-muted">Applicant signature</div>
          </div>
          <div className="relative">
            <StampSeal
              officerName={me.data?.username ?? decision.officerUsername ?? 'OFFICER'}
              date={formatDateTime(decision.decidedAt).split(',')[0] ?? ''}
            />
          </div>
          <div>
            <div className="h-10 border-b border-ink" />
            <div className="mt-1 text-[11px] text-ink-muted">Authorised officer</div>
            <div className="text-[10px] text-ink-muted">{decision.officerUsername ?? decision.officerId}</div>
          </div>
        </section>

        {/* ── Footer ─────────────────────────────────────────────────── */}
        <footer className="mt-6 border-t border-line pt-3 text-[10px] leading-relaxed text-ink-muted">
          <p>
            <strong>Decision support only.</strong> This document is generated by the Kshetrapal Farm Credit Risk
            Intelligence decision-support system. It does not itself approve, sanction or reject a loan, and
            is not an official issuance of the Government of India or any of its departments. The body text
            is drafted by an AI model (gpt-4o-mini) grounded in the assessment payload above; officer identity,
            decision and timestamps are from the audit record.
          </p>
          <p className="mt-1">
            Report {reportId} · Generated {formatDateTime(generatedAt.toISOString())} · Audience: {AUDIENCE_LABEL[validAudience]}
            {' · '}{AUDIENCE_DESCRIPTION[validAudience]}
          </p>
        </footer>
      </article>
    </div>
  );
}

function Meta({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <div className="text-[10px] uppercase tracking-wider text-ink-muted">{label}</div>
      <div className="text-ink">{value}</div>
    </div>
  );
}

/**
 * A rotated circular rubber-stamp look. Pure CSS, prints cleanly. The officer name and date are
 * from the audit record, never from the LLM.
 */
function StampSeal({ officerName, date }: { officerName: string; date: string }) {
  return (
    <div className="pointer-events-none mx-auto -rotate-6" aria-label="Digitally signed stamp">
      <div
        className="relative flex size-32 items-center justify-center rounded-full border-2 opacity-85"
        style={{ borderColor: '#0b2b5c', color: '#0b2b5c' }}
      >
        <div
          className="absolute inset-1 rounded-full border"
          style={{ borderColor: '#0b2b5c', opacity: 0.6 }}
        />
        <div className="flex flex-col items-center gap-1 text-center text-[8.5px] font-semibold uppercase tracking-wider">
          <AshokaChakra size={24} color="#0b2b5c" />
          <span>Digitally signed</span>
          <span className="text-[8px] normal-case tracking-normal">by {officerName}</span>
          <span className="text-[8px] normal-case tracking-normal">{date}</span>
        </div>
      </div>
    </div>
  );
}
