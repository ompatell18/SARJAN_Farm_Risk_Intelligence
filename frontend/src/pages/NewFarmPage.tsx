/**
 * New Farm Registration & Live Assessment workflow.
 *
 * One connected workspace that walks the loan officer through:
 *   1. Mark farm boundary on the interactive map (reuses ParcelMap and the drawing reducer).
 *   2. Enter farm + loan details.
 *   3. Live indicator analysis — the Core API registers the parcel, runs the engine, and the UI reads the
 *      agricultural indicator groups the engine returned (never fabricated progress).
 *   4. 59-feature analysis + XGBoost risk prediction + SHAP explainability from the same assessment response.
 *   5. Officer review and decision — recorded through the existing POST /assessments/{id}/decision.
 *
 * Every value shown here comes from an existing backend response. Nothing is invented or calculated in the
 * browser (areas from drawn boundaries are flagged as "browser preview" and replaced by the API's geodesic
 * area once the parcel is registered).
 */
import {
  AlertTriangle, ArrowLeft, ArrowRight, Banknote, CheckCircle2, ClipboardCheck, Clock, Cloud, Droplets,
  ExternalLink, FileCheck2, FlaskConical, Loader2, MapPinned, MousePointerClick, PenLine,
  Route as RouteIcon, Send, Sprout, XCircle,
} from 'lucide-react';
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react';
import { Link, useNavigate } from 'react-router';
import { ApiError, friendlyMessage } from '../api/errors';
import { useCreateAssessment, useCurrentUser, useModelInfo, useRecordDecision, useRegisterParcel } from '../api/queries';
import {
  DECISION_TYPES, FINANCED_CROPS, SOIL_TYPES, type AssessmentResponse, type DecisionType,
  type ParcelResponse, type RecordDecisionRequest, type RegisterParcelRequest, type SoilType,
} from '../api/types';
import {
  BenchmarkComparison, BenchmarkFindings, EvidenceQualityPanel, RedFlagsPanel,
} from '../components/assessment/AgriculturalIntelligence';
import { ExplanationPanel } from '../components/assessment/Explanation';
import { ProvenancePanel } from '../components/assessment/Provenance';
import { Disclaimers, WarningsPanel } from '../components/assessment/Warnings';
import { ParcelMap } from '../components/map/ParcelMap';
import { BASEMAPS, type BasemapId } from '../components/map/basemaps';
import { FeatureTable } from '../components/newfarm/FeatureTable';
import { RiskGauge } from '../components/newfarm/RiskGauge';
import { StageProgress, type Stage, type StageStatus } from '../components/newfarm/StageProgress';
import { Badge } from '../components/ui/Badge';
import { Button, ButtonLink } from '../components/ui/Button';
import { Card, CardBody, CardHeader } from '../components/ui/Card';
import { Alert, EmptyState, ErrorState } from '../components/ui/Feedback';
import { Field, Input, Select, Textarea } from '../components/ui/Form';
import { KeyValue, PageHeader } from '../components/ui/PageHeader';
import { cx } from '../components/ui/cx';
import { canAccess, ROLE_LABEL } from '../lib/access';
import { drawGeometry, drawReducer, EMPTY_DRAW, type DrawAction, type DrawState } from '../lib/drawing';
import {
  featureLabel, readEngineResult, type EngineView, type IndicatorGroup, type ProvenanceGroup,
} from '../lib/engine';
import { formatDateTime, formatInr, formatNumber, humanize, shortId } from '../lib/format';
import { reviewGeometry, toWkt, type ParcelGeometry } from '../lib/geo';
import { DEFAULT_SEASON, EMPTY_TERMS, newIdempotencyKey, toLoanTerms, validateLoanTerms, type LoanTermsForm } from '../lib/loanTerms';
import { isOverride, overrideExplanation } from '../lib/override';
import { validateDecision } from './DecisionPage';

const ID_RE = /^[A-Za-z0-9._:-]+$/;
const NAME_RE = /^[\p{L}\p{M}0-9 .,'()-]+$/u;

type StageId = 'boundary' | 'details' | 'indicators' | 'features' | 'review';

interface FarmForm {
  parcelId: string;
  stateName: string;
  districtName: string;
  villageName: string;
  recordedAreaHa: string;
  soilType: '' | SoilType;
}

const EMPTY_FARM: FarmForm = { parcelId: '', stateName: '', districtName: '', villageName: '', recordedAreaHa: '', soilType: '' };

function validateFarm(f: FarmForm): Partial<Record<keyof FarmForm, string>> {
  const e: Partial<Record<keyof FarmForm, string>> = {};
  const id = f.parcelId.trim();
  if (!id) e.parcelId = 'Parcel ID is required.';
  else if (id.length > 64) e.parcelId = 'At most 64 characters.';
  else if (!ID_RE.test(id)) e.parcelId = 'Use letters, digits and . _ : - only.';
  if (f.recordedAreaHa.trim()) {
    const n = Number(f.recordedAreaHa);
    if (!Number.isFinite(n) || n <= 0) e.recordedAreaHa = 'Enter a positive number of hectares.';
    else if (n > 10000) e.recordedAreaHa = 'At most 10,000 ha.';
    else if (!/^\d{1,8}(\.\d{1,4})?$/.test(f.recordedAreaHa.trim())) e.recordedAreaHa = 'Up to 4 decimal places.';
  }
  for (const k of ['stateName', 'districtName', 'villageName'] as const) {
    const v = f[k].trim();
    if (v && (v.length > 100 || !NAME_RE.test(v))) e[k] = "Up to 100 letters, digits, spaces and . , ' ( ) -";
  }
  return e;
}

// ──────────────────────────────────────────────────────────────────────────────

export function NewFarmPage() {
  const me = useCurrentUser();
  const canDecide = canAccess(me.data?.roles, 'recordDecision');
  const modelInfo = useModelInfo();
  const navigate = useNavigate();

  const [stage, setStage] = useState<StageId>('boundary');
  const [basemap, setBasemap] = useState<BasemapId>('satellite');
  const [draw, setDraw] = useState<DrawState>(EMPTY_DRAW);
  const drawRef = useRef(draw);
  const [fitKey, setFitKey] = useState(0);
  const [farm, setFarm] = useState<FarmForm>(EMPTY_FARM);
  const [terms, setTerms] = useState<LoanTermsForm>(EMPTY_TERMS);
  const [farmTouched, setFarmTouched] = useState(false);
  const [termsTouched, setTermsTouched] = useState(false);

  const register = useRegisterParcel();
  const create = useCreateAssessment();

  const draftGeometry = useMemo(() => drawGeometry(draw), [draw]);
  const geometryReview = useMemo(() => (draftGeometry ? reviewGeometry(draftGeometry) : null), [draftGeometry]);
  const registeredParcel = register.isSuccess ? register.data : null;
  const assessment = create.data?.assessment ?? null;
  const view = useMemo(() => (assessment ? readEngineResult(assessment.result) : null), [assessment]);

  const farmErrors = useMemo(() => validateFarm(farm), [farm]);
  const termsErrors = useMemo(() => validateLoanTerms(terms), [terms]);

  function applyDraw(next: DrawState) {
    drawRef.current = next;
    setDraw(next);
  }
  function onDraw(a: DrawAction) {
    const before = drawGeometry(drawRef.current);
    const next = drawReducer(drawRef.current, a);
    applyDraw(next);
    const after = drawGeometry(next);
    const changed = after !== before && JSON.stringify(after) !== JSON.stringify(before);
    if (a.type === 'finish' && changed) setFitKey((k) => k + 1);
  }

  // Stage status drives both the progress tracker and the button that moves the officer forward.
  const boundaryReady = !!draftGeometry && !draw.active && (geometryReview?.errors.length ?? 0) === 0;
  const indicatorsReady = !!assessment && !create.isPending;
  const featuresReady = indicatorsReady && assessment?.status !== 'FAILED';

  const stages: Stage[] = useMemo(() => {
    const s = (id: StageId, label: string, description: string): Stage => ({ id, label, description, status: statusFor(id) });
    function statusFor(id: StageId): StageStatus {
      if (id === stage) return 'current';
      const order: StageId[] = ['boundary', 'details', 'indicators', 'features', 'review'];
      const here = order.indexOf(stage);
      const there = order.indexOf(id);
      if (there < here) {
        if (id === 'indicators' && assessment?.status === 'FAILED') return 'warning';
        if (id === 'indicators' && view?.provenance.usesSyntheticData) return 'warning';
        return 'completed';
      }
      if (id === 'indicators' && create.isError) return 'blocked';
      return 'pending';
    }
    return [
      s('boundary', 'Mark farm boundary', 'Draw or paste the parcel polygon'),
      s('details', 'Farm & loan details', 'Parcel identity, location and loan terms'),
      s('indicators', 'Agricultural indicators', 'Live NDVI, rainfall, irrigation, market'),
      s('features', '59 features & AI risk', 'Model inputs, XGBoost prediction and SHAP'),
      s('review', 'Officer review', 'Record your human decision'),
    ];
  }, [stage, assessment, view, create.isError]);

  function jumpTo(id: string) { setStage(id as StageId); }

  // Stage advance actions ──────────────────────────────────────────────────────
  function submitBoundary() { if (boundaryReady) setStage('details'); }

  function submitDetails(ev: FormEvent) {
    ev.preventDefault();
    setFarmTouched(true);
    setTermsTouched(true);
    if (Object.keys(farmErrors).length > 0 || Object.keys(termsErrors).length > 0) return;
    if (!draftGeometry) return;
    const body: RegisterParcelRequest = {
      parcelId: farm.parcelId.trim(),
      boundaryWkt: toWkt(draftGeometry),
    };
    if (farm.recordedAreaHa.trim()) body.recordedAreaHa = Number(farm.recordedAreaHa);
    if (farm.stateName.trim()) body.stateName = farm.stateName.trim();
    if (farm.districtName.trim()) body.districtName = farm.districtName.trim();
    if (farm.villageName.trim()) body.villageName = farm.villageName.trim();
    if (farm.soilType) body.soilType = farm.soilType;
    register.mutate(body, {
      onSuccess: (p) => {
        setStage('indicators');
        // Chain the assessment call so the officer sees indicators and prediction without an extra click.
        create.mutate({ body: { parcelId: p.parcelId, loanTerms: toLoanTerms(terms) }, idempotencyKey: newIdempotencyKey() });
      },
    });
  }

  function retryAssessment() {
    if (!registeredParcel) return;
    create.mutate({ body: { parcelId: registeredParcel.parcelId, loanTerms: toLoanTerms(terms) }, idempotencyKey: newIdempotencyKey() });
  }

  function onDecisionRecorded() {
    if (assessment) navigate(`/assessments/${assessment.assessmentId}`);
  }

  // UI ────────────────────────────────────────────────────────────────────────
  const backButton = (to: StageId, label = 'Back') => (
    <Button variant="secondary" onClick={() => setStage(to)} icon={<ArrowLeft className="size-4" />}>{label}</Button>
  );

  return (
    <>
      <PageHeader
        eyebrow="Parcel management · Add new farm"
        title="New farm registration & live assessment"
        description="A guided five-stage workflow: mark the boundary, enter farm and loan details, see the live agricultural indicator analysis, review the 59-feature XGBoost prediction with its SHAP explanation, and record your officer decision."
        actions={<ButtonLink variant="secondary" to="/parcels" icon={<ArrowLeft className="size-4" />}>Back to Parcel management</ButtonLink>}
      />

      <StageProgress stages={stages} onJump={jumpTo} />

      <FarmSummary
        farm={farm}
        terms={terms}
        geometryReview={geometryReview}
        registered={registeredParcel}
        assessment={assessment}
      />

      <div className="mt-4 space-y-4">
        {stage === 'boundary' && (
          <BoundaryStage
            draw={draw}
            onDraw={onDraw}
            basemap={basemap}
            onBasemapChange={setBasemap}
            draftGeometry={draftGeometry}
            areaHa={geometryReview && geometryReview.errors.length === 0 ? geometryReview.areaHa : null}
            centroid={geometryReview?.centroid ?? null}
            errors={geometryReview?.errors ?? []}
            fitKey={fitKey}
            onContinue={submitBoundary}
            ready={boundaryReady}
          />
        )}

        {stage === 'details' && (
          <DetailsStage
            farm={farm} setFarm={setFarm} farmErrors={farmTouched ? farmErrors : {}}
            terms={terms} setTerms={setTerms} termsErrors={termsTouched ? termsErrors : {}}
            draftGeometry={draftGeometry}
            areaHa={geometryReview && geometryReview.errors.length === 0 ? geometryReview.areaHa : null}
            basemap={basemap} setBasemap={setBasemap}
            registerPending={register.isPending}
            registerError={register.error}
            onSubmit={submitDetails}
            back={backButton('boundary', 'Edit boundary')}
          />
        )}

        {stage === 'indicators' && (
          <IndicatorsStage
            isPending={create.isPending}
            error={create.error}
            onRetry={retryAssessment}
            assessment={assessment}
            view={view}
            onContinue={() => setStage('features')}
            back={backButton('details', 'Edit details')}
            canContinue={featuresReady}
          />
        )}

        {stage === 'features' && assessment && view && (
          <FeaturesStage
            assessment={assessment}
            view={view}
            canonical={modelInfo.data?.feature_names ?? []}
            canonicalCount={modelInfo.data?.feature_count
              ?? (view.features ? Object.keys(view.features).length : null)}
            onContinue={() => setStage('review')}
            back={backButton('indicators')}
          />
        )}

        {stage === 'review' && assessment && view && (
          <ReviewStage
            farm={farm} terms={terms}
            registeredParcel={registeredParcel} assessment={assessment} view={view}
            canDecide={canDecide}
            back={backButton('features')}
            onDone={onDecisionRecorded}
            modelVersion={modelInfo.data?.model_version ?? null}
            officerUsername={me.data?.username ?? me.data?.subject ?? null}
            officerRoles={me.data?.roles ?? []}
          />
        )}
      </div>
    </>
  );
}

// ─── Farm summary bar ───────────────────────────────────────────────────────────
function FarmSummary({ farm, terms, geometryReview, registered, assessment }:
  { farm: FarmForm; terms: LoanTermsForm; geometryReview: ReturnType<typeof reviewGeometry> | null;
    registered: ParcelResponse | null; assessment: AssessmentResponse | null }) {
  const area = registered?.geodesicAreaHa ?? (geometryReview && geometryReview.errors.length === 0 ? geometryReview.areaHa : null);
  const bits: Array<[string, React.ReactNode]> = [
    ['Parcel', farm.parcelId || <span className="text-ink-muted">—</span>],
    ['Location', [farm.villageName, farm.districtName, farm.stateName].filter(Boolean).join(', ') || <span className="text-ink-muted">—</span>],
    ['Area', area !== null ? `${formatNumber(area, 2)} ha${registered ? '' : ' (preview)'}` : <span className="text-ink-muted">—</span>],
    ['Loan amount', terms.loanAmountInr ? formatInr(Number(terms.loanAmountInr)) : <span className="text-ink-muted">—</span>],
    ['Crop · Season', [terms.financedCrop ? humanize(terms.financedCrop) : null, terms.financedSeason].filter(Boolean).join(' · ') || <span className="text-ink-muted">—</span>],
    ['Risk', assessment?.status === 'COMPLETED' && assessment.risk
      ? <span className={cx('font-semibold',
          assessment.risk.band === 'High' ? 'text-risk-high' :
          assessment.risk.band === 'Medium' ? 'text-risk-medium' : 'text-risk-low')}>
          {assessment.risk.band} · {(assessment.risk.probability * 100).toFixed(1)}%
        </span>
      : <span className="text-ink-muted">Pending</span>],
  ];
  return (
    <div className="rounded-xl border border-line bg-panel p-3 shadow-sm">
      <div className="grid gap-3 text-sm sm:grid-cols-3 lg:grid-cols-6">
        {bits.map(([k, v]) => (
          <div key={k} className="min-w-0">
            <div className="text-[11px] font-medium uppercase tracking-wider text-ink-muted">{k}</div>
            <div className="mt-0.5 truncate text-ink">{v}</div>
          </div>
        ))}
      </div>
    </div>
  );
}

// ─── Stage 1 — Boundary ─────────────────────────────────────────────────────────
function BoundaryStage({ draw, onDraw, basemap, onBasemapChange, draftGeometry, areaHa, centroid, errors, fitKey, onContinue, ready }:
  { draw: DrawState; onDraw: (a: DrawAction) => void; basemap: BasemapId; onBasemapChange: (b: BasemapId) => void;
    draftGeometry: ParcelGeometry | null; areaHa: number | null; centroid: { lon: number; lat: number } | null;
    errors: string[]; fitKey: number; onContinue: () => void; ready: boolean }) {
  const drawing = !!draw.active;
  const hasShape = draw.parts.length > 0;
  return (
    <Card>
      <CardHeader title="Stage 1 · Mark the farm boundary" subtitle="Draw the parcel polygon on the interactive satellite map. Area is computed as a browser preview and recomputed geodesically by the SARJAN API when the parcel is registered." icon={<MapPinned className="size-5" />} />
      <CardBody>
        <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
          <ParcelMap className="h-[26rem] min-h-[22rem] rounded-lg" geometry={draftGeometry} basemap={basemap}
            onBasemapChange={onBasemapChange} draw={draw} onDraw={onDraw} fitKey={`boundary:${fitKey}`}
            emptyMessage="Start drawing to mark the farm boundary." />
          <aside className="space-y-4">
            <div className="rounded-lg border border-line p-3">
              <p className="mb-2 text-sm font-semibold text-ink">Drawing tools</p>
              <p className="mb-3 text-xs text-ink-soft" aria-live="polite">
                {drawing
                  ? `Click the map to place each corner (${draw.active!.length} placed). Double-click the first corner or press Finish to close the shape.`
                  : hasShape ? 'Drag a corner to move it. Click a mid-point to insert a corner. Select a corner then press Delete to remove it.'
                  : 'Start drawing, then click the map to place each corner of the parcel.'}
              </p>
              <div className="flex flex-wrap gap-1.5">
                {!drawing && !hasShape && <Button size="sm" icon={<PenLine className="size-4" />} onClick={() => onDraw({ type: 'start' })}>Start drawing</Button>}
                {drawing && <>
                  <Button size="sm" icon={<CheckCircle2 className="size-4" />} onClick={() => onDraw({ type: 'finish' })} disabled={draw.active!.length < 3}>Finish shape</Button>
                  <Button size="sm" variant="secondary" onClick={() => onDraw({ type: 'undo' })} disabled={!draw.active!.length}>Undo corner</Button>
                  <Button size="sm" variant="ghost" onClick={() => onDraw({ type: 'cancel' })}>Cancel</Button>
                </>}
                {!drawing && hasShape && <>
                  <Button size="sm" variant="secondary" onClick={() => onDraw({ type: 'delete' })} disabled={!draw.selected}>Delete corner</Button>
                  <Button size="sm" variant="secondary" icon={<MousePointerClick className="size-4" />} onClick={() => onDraw({ type: 'start' })}>Add another part</Button>
                  <Button size="sm" variant="ghost" onClick={() => onDraw({ type: 'clear' })}>Clear & redraw</Button>
                </>}
              </div>
              {draw.notice && <p role="alert" className="mt-2 text-xs text-risk-medium">{draw.notice}</p>}
            </div>

            <div className="rounded-lg border border-line p-3">
              <p className="mb-2 text-xs font-semibold uppercase tracking-wider text-ink-muted">Boundary summary</p>
              <dl className="space-y-1.5 text-sm">
                <Row label="Area (browser preview)">{areaHa !== null ? `≈ ${formatNumber(areaHa, 4)} ha` : <Muted>Not computed</Muted>}</Row>
                <Row label="Centroid">
                  {centroid ? <span className="font-mono text-xs">
                    {Math.abs(centroid.lat).toFixed(6)}°{centroid.lat >= 0 ? 'N' : 'S'}, {Math.abs(centroid.lon).toFixed(6)}°{centroid.lon >= 0 ? 'E' : 'W'}
                  </span> : <Muted>—</Muted>}
                </Row>
                <Row label="Vertices">{draftGeometry ? countVertices(draftGeometry) : <Muted>—</Muted>}</Row>
                <Row label="Map layer">{BASEMAPS.find((b) => b.id === basemap)?.label ?? basemap}</Row>
              </dl>
              {errors.length > 0 && (
                <ul className="mt-2 list-disc pl-5 text-xs text-risk-high">{errors.slice(0, 4).map((e) => <li key={e}>{e}</li>)}</ul>
              )}
              <p className="mt-3 text-[11px] text-ink-muted">The authoritative geodesic area and validity checks are computed by the SARJAN API (PostGIS) when the parcel is registered.</p>
            </div>

            <Alert tone="info">
              Draw a closed polygon enclosing the entire farm. Limits: 0.01 – 100 ha, at most 10,000 vertices. The API will reject overlapping or self-intersecting rings.
            </Alert>
          </aside>
        </div>
        <div className="mt-4 flex justify-end">
          <Button onClick={onContinue} disabled={!ready} icon={<ArrowRight className="size-4" aria-hidden />}>
            Continue to farm details
          </Button>
        </div>
      </CardBody>
    </Card>
  );
}

function countVertices(g: ParcelGeometry): number {
  const rings = g.type === 'Polygon' ? [g.coordinates] : g.coordinates;
  return rings.reduce((n, p) => n + p.reduce((m, r) => m + r.length, 0), 0);
}

// ─── Stage 2 — Details ──────────────────────────────────────────────────────────
function DetailsStage({ farm, setFarm, farmErrors, terms, setTerms, termsErrors, draftGeometry, areaHa, basemap, setBasemap, registerPending, registerError, onSubmit, back }:
  { farm: FarmForm; setFarm: (f: FarmForm) => void; farmErrors: Partial<Record<keyof FarmForm, string>>;
    terms: LoanTermsForm; setTerms: (t: LoanTermsForm) => void; termsErrors: Partial<Record<keyof LoanTermsForm, string>>;
    draftGeometry: ParcelGeometry | null; areaHa: number | null;
    basemap: BasemapId; setBasemap: (b: BasemapId) => void;
    registerPending: boolean; registerError: unknown;
    onSubmit: (e: FormEvent) => void; back: React.ReactNode }) {
  const setFarmField = <K extends keyof FarmForm>(k: K) => (v: FarmForm[K]) => setFarm({ ...farm, [k]: v });
  const setTermsField = <K extends keyof LoanTermsForm>(k: K) => (v: LoanTermsForm[K]) => setTerms({ ...terms, [k]: v });
  return (
    <form onSubmit={onSubmit} noValidate className="space-y-4">
      <Card>
        <CardHeader title="Stage 2 · Farm & loan details"
          subtitle="Everything the SARJAN API needs beyond the boundary. The engine re-validates these values."
          icon={<FileCheck2 className="size-5" />} />
        <CardBody className="space-y-6">
          <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
            <div className="space-y-6">
              <section aria-labelledby="farm-section" className="space-y-4">
                <h3 id="farm-section" className="flex items-center gap-2 text-sm font-semibold text-ink"><Sprout className="size-4 text-brand-700" />Farm details</h3>
                <div className="grid gap-4 md:grid-cols-2">
                  <Field label="Parcel / application ID" required error={farmErrors.parcelId}
                    hint="A unique identifier for this farm (e.g. SYN-PB-LDH-000123). Rejected with 409 if already registered.">
                    {(id, d) => <Input id={id} aria-describedby={d} value={farm.parcelId}
                      invalid={!!farmErrors.parcelId} onChange={(e) => setFarmField('parcelId')(e.target.value)} maxLength={64} autoComplete="off" />}
                  </Field>
                  <Field label="Recorded area (ha)" error={farmErrors.recordedAreaHa}
                    hint="From the land record. The geodesic area computed by the API is kept alongside this value.">
                    {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={farm.recordedAreaHa}
                      invalid={!!farmErrors.recordedAreaHa} onChange={(e) => setFarmField('recordedAreaHa')(e.target.value)} placeholder={areaHa !== null ? `e.g. ${areaHa.toFixed(2)}` : ''} />}
                  </Field>
                  <Field label="State" error={farmErrors.stateName}>
                    {(id, d) => <Input id={id} aria-describedby={d} value={farm.stateName}
                      invalid={!!farmErrors.stateName} onChange={(e) => setFarmField('stateName')(e.target.value)} maxLength={100} />}
                  </Field>
                  <Field label="District" error={farmErrors.districtName}>
                    {(id, d) => <Input id={id} aria-describedby={d} value={farm.districtName}
                      invalid={!!farmErrors.districtName} onChange={(e) => setFarmField('districtName')(e.target.value)} maxLength={100} />}
                  </Field>
                  <Field label="Village" error={farmErrors.villageName}>
                    {(id, d) => <Input id={id} aria-describedby={d} value={farm.villageName}
                      invalid={!!farmErrors.villageName} onChange={(e) => setFarmField('villageName')(e.target.value)} maxLength={100} />}
                  </Field>
                  <Field label="Soil type" hint="Optional. Guides the agronomy benchmarks; not required by the model.">
                    {(id) => (
                      <Select id={id} value={farm.soilType} onChange={(e) => setFarmField('soilType')(e.target.value as SoilType | '')}>
                        <option value="">Not specified</option>
                        {SOIL_TYPES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
                      </Select>
                    )}
                  </Field>
                </div>
              </section>

              <section aria-labelledby="loan-section" className="space-y-4">
                <h3 id="loan-section" className="flex items-center gap-2 text-sm font-semibold text-ink"><Banknote className="size-4 text-brand-700" />Loan details</h3>
                <div className="grid gap-4 md:grid-cols-2">
                  <Field label="Loan amount (INR)" required error={termsErrors.loanAmountInr}>
                    {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={terms.loanAmountInr}
                      invalid={!!termsErrors.loanAmountInr} onChange={(e) => setTermsField('loanAmountInr')(e.target.value)} />}
                  </Field>
                  <Field label="Financed crop" hint="Optional; recorded with the application.">
                    {(id) => (
                      <Select id={id} value={terms.financedCrop} onChange={(e) => setTermsField('financedCrop')(e.target.value as LoanTermsForm['financedCrop'])}>
                        <option value="">Not specified</option>
                        {FINANCED_CROPS.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
                      </Select>
                    )}
                  </Field>
                  <Field label="Loan-to-scale-of-finance ratio" error={termsErrors.loanToSofRatio}
                    hint="Loan per hectare ÷ the district scale of finance. Give this, the scale of finance, or both.">
                    {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={terms.loanToSofRatio}
                      invalid={!!termsErrors.loanToSofRatio} onChange={(e) => setTermsField('loanToSofRatio')(e.target.value)} />}
                  </Field>
                  <Field label="Scale of finance (INR per ha)" error={termsErrors.scaleOfFinanceInrHa}>
                    {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={terms.scaleOfFinanceInrHa}
                      invalid={!!termsErrors.scaleOfFinanceInrHa} onChange={(e) => setTermsField('scaleOfFinanceInrHa')(e.target.value)} />}
                  </Field>
                  <Field label="Financed season" required error={termsErrors.financedSeason}
                    hint={`The current model supports ${DEFAULT_SEASON} only; other seasons are reported as not assessable.`}>
                    {(id, d) => <Input id={id} aria-describedby={d} value={terms.financedSeason}
                      invalid={!!termsErrors.financedSeason} onChange={(e) => setTermsField('financedSeason')(e.target.value)} />}
                  </Field>
                </div>
              </section>
            </div>

            <aside className="space-y-3">
              <p className="text-xs font-semibold uppercase tracking-wider text-ink-muted">Boundary preview</p>
              <ParcelMap className="h-60 rounded-lg" geometry={draftGeometry} basemap={basemap} onBasemapChange={setBasemap}
                emptyMessage="No boundary drawn." />
              <div className="rounded-lg border border-line bg-surface/40 p-3 text-xs text-ink-soft">
                <p className="font-medium text-ink">Area {areaHa !== null ? `≈ ${formatNumber(areaHa, 4)} ha` : '—'}</p>
                <p>Vertices {draftGeometry ? countVertices(draftGeometry) : '—'}</p>
                <p className="mt-1 text-ink-muted">The API recomputes the official area with PostGIS during registration.</p>
              </div>
            </aside>
          </div>

          {registerError ? <ErrorState error={registerError} title="The parcel was not registered" /> : null}

          <div className="flex items-center justify-between gap-3 border-t border-line pt-4">
            {back}
            <Button type="submit" loading={registerPending} icon={<Send className="size-4" />}>
              Register & start assessment
            </Button>
          </div>
        </CardBody>
      </Card>
    </form>
  );
}

// ─── Stage 3 — Indicator analysis ───────────────────────────────────────────────
const INDICATOR_GROUP_DEFS: Array<{
  id: 'vegetation' | 'weather' | 'irrigation' | 'market';
  title: string; description: string; icon: typeof Sprout;
  engineKeys: string[];               // engine indicator-group keys (several may feed one card)
  provenanceKey?: string;
}> = [
  { id: 'vegetation', title: 'Vegetation & crop health', icon: Sprout,
    description: 'NDVI, crop vigour and cropping-season patterns from the agricultural data engine.',
    engineKeys: ['seasonal_ndvi', 'crop_vegetation_health'], provenanceKey: 'seasonal_ndvi' },
  { id: 'weather', title: 'Weather & drought', icon: Cloud,
    description: 'Rainfall deviation, drought index and heat-stress exposure over the observed seasons.',
    engineKeys: ['rainfall_drought', 'temperature_heat_stress'], provenanceKey: 'rainfall_drought' },
  { id: 'irrigation', title: 'Irrigation & water availability', icon: Droplets,
    description: 'Irrigation type, reliability share and the composite water-availability index.',
    engineKeys: ['irrigation'], provenanceKey: 'irrigation' },
  { id: 'market', title: 'Market accessibility', icon: RouteIcon,
    description: 'Distance to the nearest market and paved road; road and market access composites.',
    engineKeys: ['market_road_access'], provenanceKey: 'market_road_access' },
];

type LiveState = 'waiting' | 'processing' | 'completed' | 'warning' | 'unavailable' | 'failed';

function liveStateFor(assessment: AssessmentResponse | null, group: IndicatorGroup | null, prov: ProvenanceGroup | null,
  isPending: boolean, hasError: boolean): LiveState {
  if (hasError) return 'failed';
  if (isPending || !assessment) return 'processing';
  if (assessment.status === 'FAILED') return 'failed';
  if (!group && !prov) return 'unavailable';
  if (group?.status === 'ok' && (prov?.coverageSufficient ?? true)) return 'completed';
  if (prov?.coverageSufficient === false) return 'warning';
  if (group?.messages?.length ?? 0) return 'warning';
  if (prov?.imputed || prov?.warnings?.length) return 'warning';
  if (group) return 'completed';
  return 'unavailable';
}

const LIVE_META: Record<LiveState, { label: string; icon: React.ReactNode; tone: 'brand' | 'medium' | 'high' | 'outline' | 'info' }> = {
  waiting: { label: 'Waiting', icon: <Clock className="size-3.5" />, tone: 'outline' },
  processing: { label: 'Processing', icon: <Loader2 className="size-3.5 animate-spin" />, tone: 'info' },
  completed: { label: 'Completed', icon: <CheckCircle2 className="size-3.5" />, tone: 'brand' },
  warning: { label: 'Warning', icon: <AlertTriangle className="size-3.5" />, tone: 'medium' },
  unavailable: { label: 'Unavailable', icon: <XCircle className="size-3.5" />, tone: 'outline' },
  failed: { label: 'Failed', icon: <XCircle className="size-3.5" />, tone: 'high' },
};

function IndicatorsStage({ isPending, error, onRetry, assessment, view, onContinue, back, canContinue }:
  { isPending: boolean; error: unknown; onRetry: () => void;
    assessment: AssessmentResponse | null; view: EngineView | null;
    onContinue: () => void; back: React.ReactNode; canContinue: boolean }) {
  const hasError = !!error && !isPending;
  return (
    <Card>
      <CardHeader title="Stage 3 · Live agricultural indicator analysis"
        subtitle="The SARJAN engine computes agricultural indicators from the configured data sources. Status, coverage and warnings come straight from its response — this view never fabricates progress."
        icon={<Sprout className="size-5" />} />
      <CardBody className="space-y-5">
        {view?.provenance.usesSyntheticData && (
          <Alert tone="warning" title="Synthetic demonstration data">
            This pilot runs on the SARJAN synthetic dataset. Values are structured like real indicators and come from the engine, but they are not Sentinel-2 observations, weather-station measurements or ground surveys.
          </Alert>
        )}
        {hasError && (
          <div className="space-y-3">
            <ErrorState error={error} title="The assessment engine did not respond" />
            <div className="flex justify-end"><Button onClick={onRetry}>Retry assessment</Button></div>
          </div>
        )}

        <div className="grid gap-4 md:grid-cols-2">
          {INDICATOR_GROUP_DEFS.map((def) => {
            const engineGroups = (view?.indicators ?? []).filter((g) => def.engineKeys.includes(g.key));
            const primary: IndicatorGroup | null = engineGroups[0] ?? null;
            const prov: ProvenanceGroup | null = def.provenanceKey
              ? (view?.provenance.groups.find((g) => g.key === def.provenanceKey) ?? null)
              : null;
            const state = liveStateFor(assessment, primary, prov, isPending, hasError);
            const meta = LIVE_META[state];
            const Icon = def.icon;
            return (
              <section key={def.id} className={cx('rounded-xl border p-4 transition',
                state === 'completed' && 'border-brand-200/70 bg-brand-50/30',
                state === 'warning' && 'border-risk-medium/30 bg-risk-medium-bg/20',
                state === 'failed' && 'border-risk-high/30 bg-risk-high-bg/20',
                state === 'processing' && 'border-info/30 bg-info-bg/30',
                (state === 'unavailable' || state === 'waiting') && 'border-line bg-surface/40')}>
                <div className="flex items-start justify-between gap-3">
                  <div className="flex items-start gap-2.5">
                    <span className="mt-0.5 rounded-lg bg-brand-50 p-2 text-brand-700"><Icon className="size-4" aria-hidden /></span>
                    <div>
                      <h3 className="text-sm font-semibold text-ink">{def.title}</h3>
                      <p className="mt-0.5 text-xs text-ink-muted">{def.description}</p>
                    </div>
                  </div>
                  <Badge tone={meta.tone} icon={meta.icon}>{meta.label}</Badge>
                </div>

                {state === 'processing' && (
                  <div className="mt-4 space-y-2">
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-surface" role="progressbar" aria-busy="true" aria-label="Processing">
                      <div className="h-full w-1/3 animate-pulse rounded-full bg-info/60" />
                    </div>
                    <p className="text-xs text-ink-muted">Querying the SARJAN AI-Geo engine…</p>
                  </div>
                )}

                {state !== 'processing' && engineGroups.length > 0 && (
                  <dl className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1 text-xs">
                    {engineGroups.flatMap((g) => Object.entries(g.values).slice(0, 6).map(([k, v]) => (
                      <div key={`${g.key}-${k}`} className="flex items-baseline justify-between gap-2 border-b border-line/50 py-1 last:border-0">
                        <dt className="truncate text-ink-soft">{featureLabel(k)}</dt>
                        <dd className={cx('tabular-nums', v === null || v === undefined ? 'text-ink-muted italic' : 'font-medium text-ink')}>
                          {typeof v === 'string' ? humanize(v) : formatNumber(v)}
                        </dd>
                      </div>
                    )))}
                  </dl>
                )}

                {prov && state !== 'processing' && (
                  <div className="mt-3 flex flex-wrap items-center gap-1.5 text-[11px] text-ink-muted">
                    {prov.source && <span>Source: <span className="text-ink">{prov.source}</span></span>}
                    {prov.isSynthetic && (
                      <span className="inline-flex items-center gap-1 rounded-full bg-risk-medium-bg px-1.5 py-0.5 text-risk-medium">
                        <FlaskConical className="size-3" aria-hidden /> Synthetic
                      </span>
                    )}
                    {prov.coverageSufficient === false && <span className="text-risk-medium">Insufficient coverage</span>}
                    {prov.imputed && <span className="text-risk-medium">Imputed</span>}
                    {prov.observationPeriod.length > 0 && <span>· {prov.observationPeriod.length} season record(s)</span>}
                  </div>
                )}

                {state !== 'processing' && (primary?.messages ?? []).length > 0 && (
                  <ul className="mt-2 list-disc pl-5 text-[11px] text-risk-medium">
                    {primary!.messages.slice(0, 2).map((m) => <li key={m}>{m}</li>)}
                  </ul>
                )}

                {state === 'unavailable' && !isPending && (
                  <p className="mt-3 text-xs text-ink-muted">The engine did not return this indicator group for this parcel.</p>
                )}
              </section>
            );
          })}
        </div>

        {view && (
          <details className="rounded-lg border border-line bg-surface/40">
            <summary className="cursor-pointer px-4 py-2 text-sm font-medium text-ink">Data provenance & completeness</summary>
            <div className="border-t border-line p-4"><ProvenancePanel view={view} /></div>
          </details>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-line pt-4">
          {back}
          <Button onClick={onContinue} disabled={!canContinue} icon={<ArrowRight className="size-4" aria-hidden />}>
            Continue to AI risk assessment
          </Button>
        </div>
      </CardBody>
    </Card>
  );
}

// ─── Stage 4 — 59 features + XGBoost + SHAP ─────────────────────────────────────
function FeaturesStage({ assessment, view, canonical, canonicalCount, onContinue, back }:
  { assessment: AssessmentResponse; view: EngineView; canonical: string[]; canonicalCount: number | null;
    onContinue: () => void; back: React.ReactNode }) {
  const [tab, setTab] = useState<'features' | 'risk' | 'shap'>('features');
  const canonicalCountShown = canonicalCount;
  const hasRisk = assessment.status === 'COMPLETED' && assessment.risk;
  return (
    <Card>
      <CardHeader title="Stage 4 · 59-feature analysis and AI risk assessment"
        subtitle="Model inputs the engine prepared, the XGBoost prediction it returned, and the SHAP factors that explain it."
        icon={<Sprout className="size-5" />} />
      <CardBody className="space-y-5">
        <div role="tablist" className="grid grid-cols-3 gap-1 rounded-lg border border-line-strong bg-surface p-0.5">
          {[
            { k: 'features' as const, label: `59-feature analysis${canonicalCountShown ? ` (${canonicalCountShown})` : ''}` },
            { k: 'risk' as const, label: 'XGBoost risk prediction' },
            { k: 'shap' as const, label: 'SHAP explainability' },
          ].map((t) => (
            <button key={t.k} type="button" role="tab" aria-selected={tab === t.k} onClick={() => setTab(t.k)}
              className={cx('rounded-md px-3 py-1.5 text-sm font-medium transition-colors',
                tab === t.k ? 'bg-panel text-brand-700 shadow-sm' : 'text-ink-soft hover:text-ink')}>
              {t.label}
            </button>
          ))}
        </div>

        {tab === 'features' && (
          <section aria-labelledby="features-h" className="space-y-3">
            <h3 id="features-h" className="text-sm font-semibold text-ink">Model inputs ({canonicalCountShown ?? '—'})</h3>
            <p className="text-sm text-ink-soft">
              All inputs the engine prepared for the XGBoost model. Each feature is calculated from the agricultural
              indicators above, supplied by the application, imputed by the engine, or reported as not available.
            </p>
            <FeatureTable view={view} canonical={canonical} />
          </section>
        )}

        {tab === 'risk' && (
          <section aria-labelledby="risk-h" className="space-y-4">
            <h3 id="risk-h" className="text-sm font-semibold text-ink">XGBoost risk prediction</h3>
            {hasRisk && view.prediction ? (
              <div className="grid gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
                <div className="rounded-xl border border-line bg-panel p-4">
                  <RiskGauge probability={view.prediction.probability}
                    band={view.prediction.band}
                    mediumMin={view.prediction.thresholds.mediumMin}
                    highMin={view.prediction.thresholds.highMin} />
                </div>
                <div className="space-y-4">
                  <KeyValue columns={3} items={[
                    ['Risk score', assessment.risk ? `${assessment.risk.score} / 100` : '—'],
                    ['Risk band', assessment.risk?.band ?? '—'],
                    ['Probability', assessment.risk ? `${(assessment.risk.probability * 100).toFixed(2)}%` : '—'],
                    ['Model', view.prediction.modelName ?? '—'],
                    ['Version', <code key="v" className="font-mono text-xs">{view.prediction.modelVersion ?? assessment.risk?.modelVersion ?? '—'}</code>],
                    ['Type', view.prediction.modelType ?? '—'],
                    ['Score scale', view.prediction.scoreScale ?? '—'],
                    ['Prediction point', view.prediction.predictionPoint ?? '—'],
                    ['Model input status', view.modelInputStatus ? humanize(view.modelInputStatus) : '—'],
                  ]} />
                  <ThresholdLegend
                    mediumMin={view.prediction.thresholds.mediumMin}
                    highMin={view.prediction.thresholds.highMin}
                    probability={view.prediction.probability} />
                  <Alert tone="info">
                    This is a decision-support estimate. SARJAN does not approve or reject loan applications.
                    The decision remains with the authorized human officer in the next stage.
                  </Alert>
                </div>
              </div>
            ) : (
              <EmptyState title="No risk score returned">
                The engine did not produce a risk score for this assessment. See the warnings in Stage 3 for the reason.
              </EmptyState>
            )}
          </section>
        )}

        {tab === 'shap' && (
          <section aria-labelledby="shap-h" className="space-y-4">
            <h3 id="shap-h" className="text-sm font-semibold text-ink">SHAP explainability — why the model gave this score</h3>
            <p className="text-sm text-ink-soft">
              SHAP measures each feature's contribution to the model's log-odds. Positive contributions push the
              prediction towards higher risk; negative contributions pull it towards lower risk. These are
              associations learned by the model, not statements of cause.
            </p>
            {view.explainability ? (
              <ExplanationPanel explainability={view.explainability} />
            ) : (
              <EmptyState title="No SHAP explanation available">
                Explanations exist only for assessments that produced a risk score.
              </EmptyState>
            )}
          </section>
        )}

        <div className="flex items-center justify-between gap-3 border-t border-line pt-4">
          {back}
          <Button onClick={onContinue} icon={<ArrowRight className="size-4" aria-hidden />}>
            Continue to officer review
          </Button>
        </div>
      </CardBody>
    </Card>
  );
}

function ThresholdLegend({ mediumMin, highMin, probability }:
  { mediumMin: number | null; highMin: number | null; probability: number | null }) {
  if (mediumMin === null || highMin === null) return null;
  return (
    <div className="rounded-lg border border-line bg-surface/60 p-3 text-xs text-ink-soft">
      Risk bands (from the engine): <span className="mx-1 inline-flex items-center gap-1"><span className="inline-block size-2 rounded-full bg-risk-low" />Low &lt; {(mediumMin * 100).toFixed(0)}%</span>
      <span className="mx-1 inline-flex items-center gap-1"><span className="inline-block size-2 rounded-full bg-risk-medium" />Medium {(mediumMin * 100).toFixed(0)}–{(highMin * 100).toFixed(0)}%</span>
      <span className="mx-1 inline-flex items-center gap-1"><span className="inline-block size-2 rounded-full bg-risk-high" />High ≥ {(highMin * 100).toFixed(0)}%</span>
      {probability !== null && <span className="ml-2">· This assessment: <strong className="text-ink">{(probability * 100).toFixed(2)}%</strong></span>}
    </div>
  );
}

// ─── Stage 5 — Review & decision ────────────────────────────────────────────────
interface DecisionForm { decision: DecisionType | ''; comments: string; overrideReason: string }

function ReviewStage({ farm, terms, registeredParcel, assessment, view, canDecide, back, onDone, modelVersion, officerUsername, officerRoles }:
  { farm: FarmForm; terms: LoanTermsForm; registeredParcel: ParcelResponse | null;
    assessment: AssessmentResponse; view: EngineView; canDecide: boolean;
    back: React.ReactNode; onDone: () => void; modelVersion: string | null;
    officerUsername: string | null; officerRoles: readonly string[] }) {
  const mutation = useRecordDecision(assessment.assessmentId);
  const [form, setForm] = useState<DecisionForm>({ decision: '', comments: '', overrideReason: '' });
  const [touched, setTouched] = useState(false);
  const [confirming, setConfirming] = useState(false);

  const alreadyDecided = !!assessment.officerDecision;
  const canRecord = canDecide && !alreadyDecided && assessment.status !== 'FAILED' && !!assessment.applicationId;

  useEffect(() => {
    if (mutation.isSuccess) {
      const t = setTimeout(onDone, 1200);
      return () => clearTimeout(t);
    }
    return undefined;
  }, [mutation.isSuccess, onDone]);

  const errors = validateDecision(form, assessment);
  const override = form.decision ? isOverride(assessment.status, assessment.risk?.band, form.decision) : false;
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
    <div className="grid gap-4 xl:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <Card>
        <CardHeader title="Stage 5 · Officer review & decision"
          subtitle="Review the complete assessment and record your human decision. SARJAN never decides for you."
          icon={<ClipboardCheck className="size-5" />} />
        <CardBody className="space-y-6">
          <section>
            <h3 className="mb-2 text-sm font-semibold text-ink">Farm & boundary</h3>
            <KeyValue columns={3} items={[
              ['Parcel ID', <code key="p" className="font-mono text-xs">{registeredParcel?.parcelId ?? farm.parcelId}</code>],
              ['Location', [farm.villageName, farm.districtName, farm.stateName].filter(Boolean).join(', ') || 'Not recorded'],
              ['Soil type', farm.soilType ? humanize(farm.soilType) : 'Not specified'],
              ['Geodesic area (API)', registeredParcel ? `${formatNumber(registeredParcel.geodesicAreaHa, 4)} ha` : '—'],
              ['Recorded area', registeredParcel?.recordedAreaHa != null ? `${formatNumber(registeredParcel.recordedAreaHa, 4)} ha` : (farm.recordedAreaHa ? `${formatNumber(Number(farm.recordedAreaHa), 4)} ha` : 'Not supplied')],
              ['Centroid', registeredParcel ? `${registeredParcel.centroid.lat.toFixed(5)}°, ${registeredParcel.centroid.lon.toFixed(5)}°` : '—'],
            ]} />
          </section>

          <section>
            <h3 className="mb-2 text-sm font-semibold text-ink">Loan terms</h3>
            <KeyValue columns={3} items={[
              ['Loan amount', terms.loanAmountInr ? formatInr(Number(terms.loanAmountInr)) : '—'],
              ['Loan / scale of finance', terms.loanToSofRatio || 'Derived by the engine'],
              ['Scale of finance', terms.scaleOfFinanceInrHa ? `${formatInr(Number(terms.scaleOfFinanceInrHa))} per ha` : 'Derived by the engine'],
              ['Financed crop', terms.financedCrop ? humanize(terms.financedCrop) : 'Not specified'],
              ['Financed season', terms.financedSeason],
              ['Model version', modelVersion ? <code key="m" className="font-mono text-xs">{modelVersion}</code> : (assessment.risk?.modelVersion ?? '—')],
            ]} />
          </section>

          <section>
            <h3 className="mb-2 text-sm font-semibold text-ink">AI risk assessment summary</h3>
            {assessment.status === 'COMPLETED' && assessment.risk && view.prediction ? (
              <div className="grid gap-5 lg:grid-cols-[14rem_minmax(0,1fr)]">
                <div className="rounded-xl border border-line bg-surface/60 p-3">
                  <RiskGauge probability={view.prediction.probability} band={view.prediction.band}
                    mediumMin={view.prediction.thresholds.mediumMin} highMin={view.prediction.thresholds.highMin} />
                </div>
                <div className="space-y-3">
                  <KeyValue columns={2} items={[
                    ['Risk score', `${assessment.risk.score} / 100`],
                    ['Probability', `${(assessment.risk.probability * 100).toFixed(2)}%`],
                    ['Band', assessment.risk.band],
                    ['Features missing', view.missingFeatures.length],
                  ]} />
                  <TopContributors view={view} />
                </div>
              </div>
            ) : (
              <EmptyState title="No AI risk score"><>{assessment.status === 'FAILED' ? 'The assessment failed.' : 'The engine did not produce a score.'} See the warnings panel below.</></EmptyState>
            )}
          </section>

          <section>
            <h3 className="mb-2 text-sm font-semibold text-ink">Agricultural intelligence (summary)</h3>
            <div className="grid gap-4 md:grid-cols-2">
              <MiniCountCard title="Benchmark comparison" ai={view.agriculturalIntelligence} kind="summary" />
              <MiniCountCard title="Red flags" ai={view.agriculturalIntelligence} kind="redFlags" />
            </div>
            <details className="mt-3 rounded-lg border border-line">
              <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-ink">Show benchmark comparison, YES/NO findings, red flags & evidence quality</summary>
              <div className="space-y-6 border-t border-line p-4">
                <BenchmarkComparison ai={view.agriculturalIntelligence} />
                <BenchmarkFindings ai={view.agriculturalIntelligence} />
                <RedFlagsPanel ai={view.agriculturalIntelligence} />
                <EvidenceQualityPanel ai={view.agriculturalIntelligence} />
              </div>
            </details>
          </section>

          <section>
            <h3 className="mb-2 text-sm font-semibold text-ink">Warnings, limitations & disclaimers</h3>
            <WarningsPanel view={view} />
            <div className="mt-3"><Disclaimers disclaimers={assessment.disclaimers} notice={assessment.notice} /></div>
          </section>

          {alreadyDecided && (
            <Alert tone="info" title="Decision already recorded">
              This assessment already has a recorded officer decision. It cannot be changed here.
            </Alert>
          )}

          {!alreadyDecided && !canRecord && (
            <Alert tone="warning" title="You cannot record a decision on this assessment">
              {assessment.status === 'FAILED' ? 'The assessment failed and cannot carry a decision.'
                : !assessment.applicationId ? 'This assessment has no loan application.'
                : 'Your role does not permit recording a decision here. Ask a loan officer or administrator.'}
            </Alert>
          )}

          {canRecord && !mutation.isSuccess && (
            <section aria-labelledby="decision-h" className="rounded-xl border border-line p-4">
              <h3 id="decision-h" className="text-sm font-semibold text-ink">Record your decision</h3>
              {mutation.isError && (
                <div className="mt-3">
                  {apiErr?.code === 'DECISION_ALREADY_RECORDED'
                    ? <Alert tone="warning" title="Decision already recorded">{friendlyMessage(apiErr)} <Link className="underline" to={`/assessments/${assessment.assessmentId}`}>View the assessment</Link>.</Alert>
                    : <ErrorState error={mutation.error} title="The decision was not recorded" />}
                </div>
              )}
              {confirming ? (
                <div className="mt-3 space-y-4">
                  <KeyValue items={[
                    ['Decision', humanize(form.decision)],
                    ['Override', override ? 'Yes' : 'No'],
                    ['Comments', form.comments.trim()],
                    ['Override reason', form.overrideReason.trim() || '—'],
                  ]} />
                  <Alert tone="warning">Once recorded, the decision cannot be edited or deleted. It is stored with your authenticated identity.</Alert>
                  <div className="flex justify-between">
                    <Button variant="secondary" onClick={() => setConfirming(false)} icon={<ArrowLeft className="size-4" />}>Edit</Button>
                    <Button onClick={confirm} loading={mutation.isPending} icon={<CheckCircle2 className="size-4" />}>Confirm & record</Button>
                  </div>
                </div>
              ) : (
                <form noValidate onSubmit={review} className="mt-3 space-y-4">
                  <fieldset>
                    <legend className="mb-2 text-sm font-medium text-ink">Decision<span className="ml-0.5 text-risk-high" aria-hidden>*</span></legend>
                    <div className="grid gap-2 sm:grid-cols-2">
                      {DECISION_TYPES.map((d) => (
                        <label key={d} className={cx('flex cursor-pointer gap-3 rounded-lg border p-3 text-sm focus-within:ring-2 focus-within:ring-brand-500/30',
                          form.decision === d ? 'border-brand-500 bg-brand-50' : 'border-line-strong hover:bg-surface')}>
                          <input type="radio" name="decision" value={d} checked={form.decision === d} className="mt-0.5 accent-brand-700"
                            onChange={() => setForm((f) => ({ ...f, decision: d }))} />
                          <span><span className="font-medium text-ink">{humanize(d)}</span></span>
                        </label>
                      ))}
                    </div>
                    {show('decision') && <p className="mt-1 text-xs font-medium text-risk-high">{show('decision')}</p>}
                  </fieldset>
                  {override && form.decision && (
                    <Alert tone="warning" title="This decision is an override">
                      {overrideExplanation(assessment.status, assessment.risk?.band, form.decision)} Please give a reason.
                    </Alert>
                  )}
                  <Field label="Comments" required error={show('comments')} hint="Your reasoning, as it should appear in the audit trail.">
                    {(id, d) => <Textarea id={id} aria-describedby={d} rows={4} maxLength={4000} value={form.comments} invalid={!!show('comments')}
                      onChange={(e) => setForm((f) => ({ ...f, comments: e.target.value }))} />}
                  </Field>
                  <Field label="Override reason" required={override} error={show('overrideReason') ?? serverOverrideError}
                    hint={override ? 'Required because the decision goes against the risk estimate.' : 'Only needed for an override.'}>
                    {(id, d) => <Textarea id={id} aria-describedby={d} rows={3} maxLength={2000} value={form.overrideReason} invalid={!!(show('overrideReason') ?? serverOverrideError)}
                      onChange={(e) => setForm((f) => ({ ...f, overrideReason: e.target.value }))} />}
                  </Field>
                  <div className="flex justify-end"><Button type="submit">Review decision</Button></div>
                </form>
              )}
            </section>
          )}

          {mutation.isSuccess && (
            <Alert tone="success" title="Decision recorded">
              Opening the full assessment…
            </Alert>
          )}

          <div className="flex items-center justify-between gap-3 border-t border-line pt-4">
            {back}
            <ButtonLink to={`/assessments/${assessment.assessmentId}`} variant="secondary" icon={<ExternalLink className="size-4" aria-hidden />}>
              Open full assessment
            </ButtonLink>
          </div>
        </CardBody>
      </Card>

      <div className="space-y-4">
        <Card>
          <CardHeader title="Recording as" />
          <CardBody>
            <KeyValue columns={1} items={[
              ['Officer', officerUsername ?? '—'],
              ['Role(s)', officerRoles.map((r) => ROLE_LABEL[r as keyof typeof ROLE_LABEL] ?? r).join(', ') || '—'],
              ['Assessment ID', <code key="a" className="font-mono text-xs">{shortId(assessment.assessmentId)}</code>],
              ['Created', formatDateTime(assessment.createdAt)],
              ['Status', humanize(assessment.status)],
            ]} />
            <p className="mt-3 text-xs text-ink-muted">
              The SARJAN API takes the officer identity from your Keycloak token. This page never sends an officer ID.
            </p>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title="What is checked when you submit" />
          <CardBody>
            <ul className="space-y-1.5 text-sm text-ink-soft">
              <li>✓ Signed-in identity + roles (Keycloak token)</li>
              <li>✓ Required comments and override reason (when applicable)</li>
              <li>✓ Decision is allowed for the assessment status</li>
              <li>✓ Full audit event written server-side</li>
            </ul>
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

function TopContributors({ view }: { view: EngineView }) {
  if (!view.explainability) return null;
  const inc = view.explainability.increasing.slice(0, 3);
  const dec = view.explainability.protective.slice(0, 3);
  if (inc.length === 0 && dec.length === 0) return null;
  return (
    <div className="grid gap-3 md:grid-cols-2">
      <div className="rounded-lg border border-line bg-surface/60 p-3">
        <h4 className="mb-1 text-xs font-semibold text-risk-high">Top risk-increasing factors</h4>
        <ul className="space-y-1 text-xs text-ink-soft">
          {inc.length === 0 ? <li className="text-ink-muted">None reported.</li> : inc.map((c) => (
            <li key={c.feature} className="flex items-center justify-between gap-2">
              <span className="truncate">{c.displayName}</span>
              <code className="font-mono text-ink">+{c.contribution.toFixed(3)}</code>
            </li>
          ))}
        </ul>
      </div>
      <div className="rounded-lg border border-line bg-surface/60 p-3">
        <h4 className="mb-1 text-xs font-semibold text-risk-low">Top protective factors</h4>
        <ul className="space-y-1 text-xs text-ink-soft">
          {dec.length === 0 ? <li className="text-ink-muted">None reported.</li> : dec.map((c) => (
            <li key={c.feature} className="flex items-center justify-between gap-2">
              <span className="truncate">{c.displayName}</span>
              <code className="font-mono text-ink">{c.contribution.toFixed(3)}</code>
            </li>
          ))}
        </ul>
      </div>
    </div>
  );
}

function MiniCountCard({ title, ai, kind }:
  { title: string; ai: EngineView['agriculturalIntelligence']; kind: 'summary' | 'redFlags' }) {
  if (!ai) return <div className="rounded-lg border border-dashed border-line bg-surface/40 p-4 text-sm text-ink-muted">{title}: not available</div>;
  if (kind === 'summary') {
    const s = ai.summary;
    return (
      <div className="rounded-lg border border-line p-4">
        <h4 className="text-sm font-semibold text-ink">{title}</h4>
        <div className="mt-2 grid grid-cols-5 gap-2 text-center text-xs">
          <Stat label="Meets" value={s.meets} tone="brand" />
          <Stat label="Above" value={s.above} tone="medium" />
          <Stat label="Below" value={s.below} tone="high" />
          <Stat label="Attn." value={s.requiresAttention} tone="medium" />
          <Stat label="Insuff." value={s.insufficient} tone="outline" />
        </div>
      </div>
    );
  }
  const counts = { critical: 0, high: 0, moderate: 0, low: 0 } as Record<string, number>;
  for (const f of ai.redFlags) counts[f.severity] = (counts[f.severity] ?? 0) + 1;
  return (
    <div className="rounded-lg border border-line p-4">
      <h4 className="text-sm font-semibold text-ink">{title}</h4>
      <div className="mt-2 grid grid-cols-4 gap-2 text-center text-xs">
        <Stat label="Critical" value={counts.critical ?? 0} tone="high" />
        <Stat label="High" value={counts.high ?? 0} tone="high" />
        <Stat label="Moderate" value={counts.moderate ?? 0} tone="medium" />
        <Stat label="Low" value={counts.low ?? 0} tone="brand" />
      </div>
    </div>
  );
}

function Stat({ label, value, tone }: { label: string; value: number; tone: 'brand' | 'medium' | 'high' | 'outline' }) {
  const toneCls = tone === 'brand' ? 'text-brand-700' : tone === 'medium' ? 'text-risk-medium' : tone === 'high' ? 'text-risk-high' : 'text-ink-soft';
  return (
    <div className="rounded-md bg-surface p-2">
      <div className={cx('text-lg font-semibold tabular-nums', toneCls)}>{value}</div>
      <div className="text-[10px] uppercase tracking-wider text-ink-muted">{label}</div>
    </div>
  );
}

// ─── tiny shared bits ───────────────────────────────────────────────────────────
function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-baseline justify-between gap-3 border-b border-line/60 pb-1 last:border-0">
      <dt className="text-xs text-ink-muted">{label}</dt>
      <dd className="text-right text-ink">{children}</dd>
    </div>
  );
}
function Muted({ children }: { children: React.ReactNode }) {
  return <span className="text-ink-muted">{children}</span>;
}

