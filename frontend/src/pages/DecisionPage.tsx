import { ArrowLeft, CheckCircle2, ClipboardCheck, UserRound } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { Link, useParams } from 'react-router';
import { ApiError, friendlyMessage } from '../api/errors';
import { useAssessment, useCurrentUser, useRecordDecision } from '../api/queries';
import { DECISION_TYPES, type AssessmentResponse, type DecisionType, type RecordDecisionRequest } from '../api/types';
import { RiskBandBadge, StatusBadge } from '../components/assessment/Badges';
import { DecisionSummary } from '../components/assessment/DecisionSummary';
import { LoanSanctionRecommendation } from '../components/assessment/LoanSanctionRecommendation';
import { RiskEstimate } from '../components/assessment/RiskEstimate';
import { DraftCommentButton, OverrideCoachButton } from '../components/decision/OfficerAiTools';
import { Button, ButtonLink } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { Alert, EmptyState, ErrorState, Spinner } from '../components/ui/Feedback';
import { Field, Textarea } from '../components/ui/Form';
import { KeyValue, PageHeader } from '../components/ui/PageHeader';
import { cx } from '../components/ui/cx';
import { ROLE_LABEL } from '../lib/access';
import { readEngineResult } from '../lib/engine';
import { formatInr, humanize, shortId } from '../lib/format';
import { computeLoanSanctionPlan } from '../lib/loanSanction';
import { isOverride, overrideExplanation } from '../lib/override';

const DECISION_HELP: Record<DecisionType, string> = {
  APPROVE: 'You approve the loan application.',
  REJECT: 'You reject the loan application.',
  REFER_FOR_REVIEW: 'Send the application for further review.',
  REQUEST_MORE_INFORMATION: 'Ask the applicant for more information.',
};

interface DecisionForm { decision: DecisionType | ''; comments: string; overrideReason: string }

export function validateDecision(f: DecisionForm, a: Pick<AssessmentResponse, 'status' | 'risk'>): Partial<Record<keyof DecisionForm, string>> {
  const e: Partial<Record<keyof DecisionForm, string>> = {};
  if (!f.decision) e.decision = 'Choose a decision.';
  if (!f.comments.trim()) e.comments = 'Comments are required.';
  else if (f.comments.length > 4000) e.comments = 'At most 4,000 characters.';
  if (f.overrideReason.length > 2000) e.overrideReason = 'At most 2,000 characters.';
  else if (f.decision && isOverride(a.status, a.risk?.band, f.decision) && !f.overrideReason.trim()) {
    e.overrideReason = 'An override reason is required for this decision.';
  }
  return e;
}

export function DecisionPage() {
  const { assessmentId = '' } = useParams();
  const q = useAssessment(assessmentId);
  const me = useCurrentUser();
  const mutation = useRecordDecision(assessmentId);
  const [form, setForm] = useState<DecisionForm>({ decision: '', comments: '', overrideReason: '' });
  const [touched, setTouched] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [selectedSanctionId, setSelectedSanctionId] = useState<string>('');

  if (q.isPending) return <Spinner />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const a = q.data;
  const back = <ButtonLink variant="secondary" to={`/assessments/${a.assessmentId}`} icon={<ArrowLeft className="size-4" />}>Back to assessment</ButtonLink>;
  const header = <PageHeader eyebrow={`Assessment ${shortId(a.assessmentId)} · parcel ${a.parcelId}`} title="Record officer decision" actions={back} />;

  if (mutation.isSuccess) {
    return (
      <>{header}
        <Card>
          <CardHeader title="Decision recorded" icon={<CheckCircle2 className="size-5" />} subtitle="Stored and audited under your authenticated identity" />
          <CardBody><DecisionSummary decision={mutation.data} /></CardBody>
        </Card>
      </>
    );
  }
  if (a.officerDecision) {
    return (
      <>{header}
        <Alert tone="info" title="A decision is already recorded" className="mb-4">Only one decision can be recorded per assessment; it cannot be changed here.</Alert>
        <Card><CardHeader title="Recorded decision" /><CardBody><DecisionSummary decision={a.officerDecision} /></CardBody></Card>
      </>
    );
  }
  if (a.status === 'FAILED' || !a.applicationId) {
    return <>{header}<EmptyState title="This assessment cannot carry a decision">{a.status === 'FAILED' ? 'The assessment failed, so there is nothing to decide on. Correct the problem and run a new assessment.' : 'The assessment has no loan application.'}</EmptyState></>;
  }

  const errors = validateDecision(form, a);
  const engineView = readEngineResult(a.result);
  const rawAsked = Number(engineView.loanTerms?.loan_amount_inr ?? 0);
  const sanctionPlan = a.risk && Number.isFinite(rawAsked) && rawAsked > 0
    ? computeLoanSanctionPlan(rawAsked, a.risk.score, a.risk.band)
    : null;
  const activeSanctionId = selectedSanctionId || (sanctionPlan ? `pct-${sanctionPlan.recommendedPercentage}` : '');
  const selectedSanction = sanctionPlan?.options.find((o) => o.id === activeSanctionId) ?? sanctionPlan?.options[0] ?? null;
  const override = form.decision ? isOverride(a.status, a.risk?.band, form.decision) : false;
  const show = (k: keyof DecisionForm) => (touched ? errors[k] : undefined);
  const apiErr = mutation.error instanceof ApiError ? mutation.error : null;
  const serverOverrideError = apiErr?.code === 'OVERRIDE_REASON_REQUIRED' ? friendlyMessage(apiErr) : undefined;

  function review(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    if (Object.keys(errors).length === 0) setConfirming(true);
  }

  function confirm() {
    const body: RecordDecisionRequest = { decision: form.decision as DecisionType, comments: form.comments.trim() };
    if (form.overrideReason.trim()) body.overrideReason = form.overrideReason.trim();
    mutation.mutate(body, { onError: () => setConfirming(false) });
  }

  return (
    <>{header}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
        <Card>
          <CardHeader title={confirming ? 'Confirm your decision' : 'Your decision'} icon={<ClipboardCheck className="size-5" />} />
          <CardBody>
            {mutation.isError && (
              <div className="mb-4">
                {apiErr?.code === 'DECISION_ALREADY_RECORDED'
                  ? <Alert tone="warning" title="Decision already recorded">{friendlyMessage(apiErr)} <Link className="underline" to={`/assessments/${a.assessmentId}`}>View the assessment</Link> to see it.</Alert>
                  : <ErrorState error={mutation.error} title="The decision was not recorded" />}
              </div>
            )}
            {confirming ? (
              <div className="space-y-4" data-testid="decision-confirm">
                <KeyValue items={[
                  ['Decision', humanize(form.decision)],
                  ...(selectedSanction ? [['Sanction amount', `${formatInr(selectedSanction.amountInr)} (${selectedSanction.percentage}% of asked)`] as [string, string]] : []),
                  ['Override', override ? 'Yes' : 'No'],
                  ['Comments', form.comments.trim()],
                  ['Override reason', form.overrideReason.trim() || '—'],
                ]} />
                <Alert tone="warning">Once recorded, the decision cannot be edited or deleted. It is stored with your authenticated identity.</Alert>
                <div className="flex justify-between">
                  <Button variant="secondary" onClick={() => setConfirming(false)} icon={<ArrowLeft className="size-4" />}>Edit</Button>
                  <Button onClick={confirm} loading={mutation.isPending} icon={<CheckCircle2 className="size-4" />}>Confirm and record</Button>
                </div>
              </div>
            ) : (
              <form noValidate onSubmit={review} className="space-y-5">
                {sanctionPlan && (
                  <LoanSanctionRecommendation
                    plan={sanctionPlan}
                    selectedOptionId={activeSanctionId}
                    onSelectOption={(opt) => setSelectedSanctionId(opt.id)}
                  />
                )}
                <fieldset>
                  <legend className="mb-2 text-sm font-medium text-ink">Decision<span className="ml-0.5 text-risk-high" aria-hidden>*</span></legend>
                  <div className="grid gap-2 sm:grid-cols-2">
                    {DECISION_TYPES.map((d) => (
                      <label key={d} className={cx('flex cursor-pointer gap-3 rounded-lg border p-3 text-sm focus-within:ring-2 focus-within:ring-brand-500/30',
                        form.decision === d ? 'border-brand-500 bg-brand-50' : 'border-line-strong hover:bg-surface')}>
                        <input type="radio" name="decision" value={d} checked={form.decision === d} className="mt-0.5 accent-brand-700"
                          onChange={() => setForm((f) => ({ ...f, decision: d }))} />
                        <span><span className="font-medium text-ink">{humanize(d)}</span><span className="block text-xs text-ink-muted">{DECISION_HELP[d]}</span></span>
                      </label>
                    ))}
                  </div>
                  {show('decision') && <p className="mt-1 text-xs font-medium text-risk-high">{show('decision')}</p>}
                </fieldset>
                {override && form.decision && (
                  <Alert tone="warning" title="This decision is an override">{overrideExplanation(a.status, a.risk?.band, form.decision)} Please give a reason.</Alert>
                )}
                <Field label="Comments" required error={show('comments')} hint="Your reasoning, as it should appear in the audit trail.">
                  {(id, d) => <Textarea id={id} aria-describedby={d} rows={4} maxLength={4000} value={form.comments} invalid={!!show('comments')}
                    onChange={(e) => setForm((f) => ({ ...f, comments: e.target.value }))} />}
                </Field>
                <DraftCommentButton
                  assessment={a}
                  decision={form.decision}
                  officerNote={form.comments}
                  onAdopt={(text) => setForm((f) => ({ ...f, comments: text }))}
                />
                <Field label="Override reason" required={override} error={show('overrideReason') ?? serverOverrideError}
                  hint={override ? 'Required because the decision goes against the risk estimate.' : 'Only needed for an override.'}>
                  {(id, d) => <Textarea id={id} aria-describedby={d} rows={3} maxLength={2000} value={form.overrideReason} invalid={!!(show('overrideReason') ?? serverOverrideError)}
                    onChange={(e) => setForm((f) => ({ ...f, overrideReason: e.target.value }))} />}
                </Field>
                {override && (
                  <OverrideCoachButton
                    assessment={a}
                    decision={form.decision}
                    officerReason={form.overrideReason}
                    onAdopt={(text) => setForm((f) => ({ ...f, overrideReason: text }))}
                  />
                )}
                <div className="flex justify-end"><Button type="submit">Review decision</Button></div>
              </form>
            )}
          </CardBody>
        </Card>
        <div className="space-y-6">
          <Card>
            <CardHeader title="Recording as" icon={<UserRound className="size-5" />} />
            <CardBody>
              {me.data ? (
                <KeyValue columns={1} items={[
                  ['Signed-in officer', <span key="u" data-testid="officer-identity">{me.data.username ?? me.data.subject}</span>],
                  ['Role(s)', me.data.roles.map((r) => ROLE_LABEL[r]).join(', ')],
                ]} />
              ) : <Spinner />}
              <p className="mt-3 text-xs text-ink-muted">The Kshetrapal API takes the officer identity from your Keycloak token. This page never sends an officer ID.</p>
            </CardBody>
          </Card>
          <Card>
            <CardHeader title="Assessment" action={<StatusBadge status={a.status} />} />
            <CardBody className="space-y-3">
              {a.status === 'COMPLETED' && a.risk && <div className="flex items-center gap-2 text-sm">Risk band <RiskBandBadge band={a.risk.band} /></div>}
              <RiskEstimate assessment={a} />
            </CardBody>
          </Card>
        </div>
      </div>
    </>
  );
}
