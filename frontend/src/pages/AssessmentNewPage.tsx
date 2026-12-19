import { ArrowLeft, ArrowRight, ExternalLink, Send } from 'lucide-react';
import { useState } from 'react';
import { Link, useSearchParams } from 'react-router';
import { useCreateAssessment, useParcel } from '../api/queries';
import { FINANCED_CROPS, type AssessmentResponse } from '../api/types';
import { ExplanationPanel } from '../components/assessment/Explanation';
import { AgriculturalIndicatorForm } from '../components/assessment/AgriculturalIndicatorForm';
import { RiskEstimate } from '../components/assessment/RiskEstimate';
import { Disclaimers, WarningsPanel } from '../components/assessment/Warnings';
import { ParcelLookup } from '../components/parcel/ParcelLookup';
import { ParcelSummary } from '../components/parcel/ParcelSummary';
import { Button, ButtonLink } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { Alert, EmptyState, ErrorState, Spinner } from '../components/ui/Feedback';
import { Field, Input, Select } from '../components/ui/Form';
import { KeyValue, PageHeader } from '../components/ui/PageHeader';
import { Stepper } from '../components/ui/Stepper';
import { ApiError } from '../api/errors';
import { readEngineResult } from '../lib/engine';
import { formatInr, humanize } from '../lib/format';
import { DEFAULT_SEASON, EMPTY_TERMS, formatLoanTenure, newIdempotencyKey, toLoanTerms, validateLoanTerms, type LoanTermsForm } from '../lib/loanTerms';
import { createEmptyIndicators, toAgriculturalIndicators, validateIndicators, type IndicatorFormState } from '../lib/indicators';

const STEPS = ['Select parcel', 'Loan terms', 'Review', 'Submit', 'Result'];

export function AssessmentNewPage() {
  const [params] = useSearchParams();
  const [step, setStep] = useState(0);
  const [parcelId, setParcelId] = useState(params.get('parcelId') ?? '');
  const [terms, setTerms] = useState<LoanTermsForm>(EMPTY_TERMS);
  const [indicators, setIndicators] = useState<IndicatorFormState>(() => createEmptyIndicators('AUTO'));
  const [touched, setTouched] = useState(false);
  const [idemKey, setIdemKey] = useState(newIdempotencyKey);
  const parcel = useParcel(parcelId || undefined);
  const create = useCreateAssessment();
  const errors = validateLoanTerms(terms);
  const indicatorValidation = validateIndicators(indicators);
  const set = (k: keyof LoanTermsForm) => (v: string) => { setTerms((t) => ({ ...t, [k]: v })); setIdemKey(newIdempotencyKey()); };
  const show = (k: keyof LoanTermsForm) => (touched ? errors[k] : undefined);

  function submit() {
    setStep(3);
    const ag = toAgriculturalIndicators(indicators);
    const body = {
      parcelId,
      loanTerms: toLoanTerms(terms),
      ...(indicators.dataMode !== 'AUTO' ? { dataMode: indicators.dataMode } : {}),
      ...(ag ? { agriculturalIndicators: ag } : {}),
    };
    create.mutate({ body, idempotencyKey: idemKey }, {
      onSuccess: () => setStep(4),
    });
  }

  function restart() {
    create.reset(); setStep(0); setParcelId(''); setTerms(EMPTY_TERMS);
    setIndicators(createEmptyIndicators('AUTO')); setTouched(false); setIdemKey(newIdempotencyKey());
  }

  return (
    <>
      <PageHeader eyebrow="Assessments" title="New farm assessment"
        description="Estimate the credit risk of an agricultural loan for a registered parcel. The result supports your decision; it never approves or rejects a loan." />
      <Stepper steps={STEPS} current={step} />

      {step === 0 && (
        <Card>
          <CardHeader title="1. Select a registered parcel" />
          <CardBody className="space-y-5">
            <ParcelLookup initial={parcelId} onSelect={setParcelId} />
            {parcelId && (parcel.isPending ? <Spinner label="Looking up parcel…" />
              : parcel.isError ? (parcel.error instanceof ApiError && parcel.error.isNotFound
                ? <Alert tone="warning" title="Parcel not registered">No registered parcel has the ID “{parcelId}”. <Link className="underline" to="/parcels/new-farm">Register it first</Link> if your role allows.</Alert>
                : <ErrorState error={parcel.error} onRetry={() => void parcel.refetch()} />)
              : <div className="rounded-lg border border-line p-4"><ParcelSummary parcel={parcel.data} /></div>)}
            <div className="flex justify-end">
              <Button disabled={!parcel.isSuccess} onClick={() => setStep(1)}>Continue <ArrowRight className="size-4" aria-hidden /></Button>
            </div>
          </CardBody>
        </Card>
      )}

      {step === 1 && (
        <Card>
          <CardHeader title="2. Loan terms" subtitle={`Parcel ${parcelId}`} />
          <CardBody>
            <form noValidate onSubmit={(e) => {
              e.preventDefault();
              setTouched(true);
              if (Object.keys(errors).length === 0 && Object.keys(indicatorValidation.errors).length === 0) setStep(2);
            }} className="space-y-5">
              <div className="grid gap-4 md:grid-cols-2">
                <Field label="Loan amount (INR)" required error={show('loanAmountInr')}>
                  {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={terms.loanAmountInr} invalid={!!show('loanAmountInr')} onChange={(e) => set('loanAmountInr')(e.target.value)} />}
                </Field>
                <Field label="Financed crop" hint="Optional. Recorded with the application.">
                  {(id, d) => (
                    <Select id={id} aria-describedby={d} value={terms.financedCrop} onChange={(e) => set('financedCrop')(e.target.value)}>
                      <option value="">Not specified</option>
                      {FINANCED_CROPS.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
                    </Select>
                  )}
                </Field>
                <Field label="Loan-to-scale-of-finance ratio" error={show('loanToSofRatio')} hint="Loan per hectare ÷ the district scale of finance. Give this, the scale of finance, or both.">
                  {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={terms.loanToSofRatio} invalid={!!show('loanToSofRatio')} onChange={(e) => set('loanToSofRatio')(e.target.value)} />}
                </Field>
                <Field label="Scale of finance (INR per ha)" error={show('scaleOfFinanceInrHa')}>
                  {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={terms.scaleOfFinanceInrHa} invalid={!!show('scaleOfFinanceInrHa')} onChange={(e) => set('scaleOfFinanceInrHa')(e.target.value)} />}
                </Field>
                <Field label="Loan tenure (months)" error={show('loanTenureMonths')}
                  hint={formatLoanTenure(terms.loanTenureMonths) ?? 'Duration the loan is requested for (1–360 months, e.g. 6, 12, 24, 36).'}>
                  {(id, d) => <Input id={id} aria-describedby={d} inputMode="numeric" placeholder="12" value={terms.loanTenureMonths} invalid={!!show('loanTenureMonths')} onChange={(e) => set('loanTenureMonths')(e.target.value)} />}
                </Field>
                <Field label="Financed season" required error={show('financedSeason')} hint={`The current model supports ${DEFAULT_SEASON} only; other seasons are reported by the engine as not assessable.`}>
                  {(id, d) => <Input id={id} aria-describedby={d} value={terms.financedSeason} invalid={!!show('financedSeason')} onChange={(e) => set('financedSeason')(e.target.value)} />}
                </Field>
              </div>
              <AgriculturalIndicatorForm
                value={indicators}
                onChange={(next) => { setIndicators(next); setIdemKey(newIdempotencyKey()); }}
                validation={indicatorValidation}
                touched={touched}
              />
              <div className="flex justify-between">
                <Button variant="secondary" onClick={() => setStep(0)} icon={<ArrowLeft className="size-4" />}>Back</Button>
                <Button type="submit">Review <ArrowRight className="size-4" aria-hidden /></Button>
              </div>
            </form>
          </CardBody>
        </Card>
      )}

      {step === 2 && parcel.data && (
        <Card>
          <CardHeader title="3. Review before submitting" />
          <CardBody className="space-y-5">
            <ParcelSummary parcel={parcel.data} />
            <div className="border-t border-line pt-4">
              <KeyValue columns={3} items={[
                ['Loan amount', formatInr(Number(terms.loanAmountInr))],
                ['Loan / scale of finance', terms.loanToSofRatio || 'Derived by the engine'],
                ['Scale of finance', terms.scaleOfFinanceInrHa ? `${formatInr(Number(terms.scaleOfFinanceInrHa))} per ha` : 'Derived by the engine'],
                ['Financed crop', terms.financedCrop ? humanize(terms.financedCrop) : 'Not specified'],
                ['Financed season', terms.financedSeason],
              ]} />
            </div>
            <Alert tone="info">Submitting creates a loan application and runs the assessment engine. The result is stored and audited under your account.</Alert>
            <div className="flex justify-between">
              <Button variant="secondary" onClick={() => setStep(1)} icon={<ArrowLeft className="size-4" />}>Edit terms</Button>
              <Button onClick={submit} icon={<Send className="size-4" />}>Submit assessment</Button>
            </div>
          </CardBody>
        </Card>
      )}

      {step === 3 && (
        <Card>
          <CardHeader title="4. Submitting" />
          <CardBody>
            {create.isPending && <Spinner label="Running the assessment… this can take up to a minute." />}
            {create.isError && (
              <div className="space-y-4">
                <ErrorState error={create.error} title="The assessment was not created" />
                <div className="flex justify-between">
                  <Button variant="secondary" onClick={() => { create.reset(); setStep(2); }} icon={<ArrowLeft className="size-4" />}>Back to review</Button>
                  <Button onClick={submit}>Retry</Button>
                </div>
              </div>
            )}
          </CardBody>
        </Card>
      )}

      {step === 4 && create.data && <AssessmentResult created={create.data.created} result={create.data.assessment} onRestart={restart} />}
      {step === 4 && !create.data && <EmptyState title="No result" />}
    </>
  );
}

function AssessmentResult({ result, created, onRestart }: { result: AssessmentResponse; created: boolean; onRestart: () => void }) {
  const view = readEngineResult(result.result);
  return (
    <div className="space-y-6">
      {!created && <Alert tone="info" title="Existing assessment returned">This exact request was already submitted, so the stored assessment is shown instead of creating a duplicate.</Alert>}
      <Card>
        <CardHeader title="5. Assessment result" subtitle={`Assessment ${result.assessmentId}`}
          action={<ButtonLink variant="secondary" size="sm" to={`/assessments/${result.assessmentId}`} icon={<ExternalLink className="size-4" />}>Full details</ButtonLink>} />
        <CardBody className="space-y-5">
          <RiskEstimate assessment={result} view={view} />
          {view.explainability && <ExplanationPanel explainability={view.explainability} />}
        </CardBody>
      </Card>
      <Card><CardHeader title="Warnings and limitations" /><CardBody><WarningsPanel view={view} /></CardBody></Card>
      <Card><CardHeader title="Disclaimers" /><CardBody><Disclaimers disclaimers={result.disclaimers} notice={result.notice} /></CardBody></Card>
      <div className="flex flex-wrap justify-end gap-2">
        <Button variant="secondary" onClick={onRestart}>Start another assessment</Button>
        {result.status !== 'FAILED' && result.applicationId && (
          <ButtonLink to={`/assessments/${result.assessmentId}/decision`}>Record officer decision</ButtonLink>
        )}
      </div>
    </div>
  );
}
