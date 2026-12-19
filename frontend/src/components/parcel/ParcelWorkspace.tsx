import { CheckCircle2, Copy, Eraser, FilePlus2, MapPinned, MousePointerClick, PenLine, Plus, Search, Trash2, Undo2, X } from 'lucide-react';
import { useMemo, useRef, useState, type FormEvent, type ReactNode } from 'react';
import { ApiError } from '../../api/errors';
import { useCurrentUser, useParcel, useRegisterParcel } from '../../api/queries';
import { SOIL_TYPES, type ParcelResponse, type RegisterParcelRequest, type SoilType } from '../../api/types';
import { canAccess } from '../../lib/access';
import { drawGeometry, drawReducer, EMPTY_DRAW, type DrawAction, type DrawState } from '../../lib/drawing';
import { formatDateTime, humanize } from '../../lib/format';
import { parseWkt, reviewGeometry, toWkt, type ParcelGeometry } from '../../lib/geo';
import { checkWkt } from '../../lib/wkt';
import { ParcelMap } from '../map/ParcelMap';
import type { BasemapId } from '../map/basemaps';
import { Button, ButtonLink } from '../ui/Button';
import { Alert, ErrorState, Spinner } from '../ui/Feedback';
import { Field, Input, Select, Textarea } from '../ui/Form';
import { cx } from '../ui/cx';
import { ParcelInfoPanel, type ParcelInfo, type ValidationState } from './ParcelInfoPanel';
import { ParcelLookup } from './ParcelLookup';

const ID_RE = /^[A-Za-z0-9._:-]+$/;
const NAME_RE = /^[\p{L}\p{M}0-9 .,'()-]+$/u;

export interface ParcelFormState { parcelId: string; boundaryWkt: string; recordedAreaHa: string; stateName: string; districtName: string; villageName: string; soilType: '' | SoilType }
export const EMPTY_FORM: ParcelFormState = { parcelId: '', boundaryWkt: '', recordedAreaHa: '', stateName: '', districtName: '', villageName: '', soilType: '' };

/** Mirrors the RegisterParcelRequest bean-validation rules; the backend re-validates geometry with PostGIS. */
export function validateParcel(f: ParcelFormState): Partial<Record<keyof ParcelFormState, string>> {
  const e: Partial<Record<keyof ParcelFormState, string>> = {};
  const id = f.parcelId.trim();
  if (!id) e.parcelId = 'Parcel ID is required.';
  else if (id.length > 64) e.parcelId = 'At most 64 characters.';
  else if (!ID_RE.test(id)) e.parcelId = 'Use letters, digits and . _ : - only.';
  const wkt = checkWkt(f.boundaryWkt);
  if (!wkt.ok) e.boundaryWkt = wkt.errors[0];
  else if (f.boundaryWkt.length > 200000) e.boundaryWkt = 'The boundary text is too long (max 200,000 characters).';
  if (f.recordedAreaHa.trim()) {
    const n = Number(f.recordedAreaHa);
    if (!Number.isFinite(n) || n <= 0) e.recordedAreaHa = 'Enter a positive number of hectares.';
    else if (n > 10000) e.recordedAreaHa = 'At most 10,000 ha.';
    else if (!/^\d{1,8}(\.\d{1,4})?$/.test(f.recordedAreaHa.trim())) e.recordedAreaHa = 'Up to 4 decimal places.';
  }
  for (const k of ['stateName', 'districtName', 'villageName'] as const) {
    const v = f[k].trim();
    if (v && (v.length > 100 || !NAME_RE.test(v))) e[k] = 'Up to 100 letters, digits, spaces and . , \' ( ) -';
  }
  return e;
}

type Tab = 'find' | 'new';
type Method = 'wkt' | 'draw';

/**
 * GIS parcel workspace: find a stored parcel (read-only) or enter/draw a new boundary and register it through the
 * existing POST /api/v1/parcels. Stored parcels are never modified: there is no update endpoint, and reusing a
 * stored boundary starts a NEW registration that needs its own parcel ID (a duplicate ID is refused with 409).
 */
export function ParcelWorkspace({ initialTab }: { initialTab: Tab }) {
  const me = useCurrentUser();
  const canRegister = canAccess(me.data?.roles, 'registerParcel');
  const [tab, setTab] = useState<Tab>(initialTab);
  const [layer, setLayer] = useState<BasemapId>('street');
  const [viewId, setViewId] = useState('');
  const stored = useParcel(viewId || undefined);
  const storedGeometry = useMemo(() => (stored.data ? parseWkt(stored.data.boundaryWkt).geometry : null), [stored.data]);

  // new-boundary state
  const [form, setForm] = useState<ParcelFormState>(EMPTY_FORM);
  const [touched, setTouched] = useState(false);
  const [method, setMethod] = useState<Method>('wkt');
  const [draw, setDraw] = useState<DrawState>(EMPTY_DRAW);
  const drawRef = useRef(draw);
  const [fitKey, setFitKey] = useState(0);
  const mutation = useRegisterParcel();
  const errors = useMemo(() => validateParcel(form), [form]);
  const wktCheck = useMemo(() => checkWkt(form.boundaryWkt), [form.boundaryWkt]);
  const draftGeometry = drawGeometry(draw);
  const review = useMemo(() => (draftGeometry ? reviewGeometry(draftGeometry) : null), [draftGeometry]);

  const set = (k: keyof ParcelFormState) => (v: string) => setForm((f) => ({ ...f, [k]: v }));
  const show = (k: keyof ParcelFormState) => (touched ? errors[k] : undefined);

  function applyDraw(next: DrawState, syncText: boolean) {
    drawRef.current = next;
    setDraw(next);
    if (syncText) {
      const g = drawGeometry(next);
      setForm((f) => ({ ...f, boundaryWkt: g ? toWkt(g) : '' }));
    }
  }
  /** Map edits regenerate the WKT text; typing WKT loads the parsed shape. */
  function onDraw(a: DrawAction) {
    const before = drawGeometry(drawRef.current);
    const next = drawReducer(drawRef.current, a);
    const changed = drawGeometry(next) !== before && JSON.stringify(drawGeometry(next)) !== JSON.stringify(before);
    applyDraw(next, changed);
    if (a.type === 'finish' && changed) setFitKey((k) => k + 1);
  }
  function onWktChange(text: string) {
    set('boundaryWkt')(text);
    const parsed = parseWkt(text);
    applyDraw(drawReducer(EMPTY_DRAW, { type: 'load', geometry: parsed.ok ? parsed.geometry : null }), false);
    if (parsed.ok) setFitKey((k) => k + 1);
  }
  function startFrom(p: ParcelResponse, g: ParcelGeometry) {
    mutation.reset();
    setForm({ ...EMPTY_FORM, boundaryWkt: p.boundaryWkt, stateName: p.location.stateName ?? '', districtName: p.location.districtName ?? '',
      villageName: p.location.villageName ?? '', soilType: p.soilType ?? '' });
    applyDraw(drawReducer(EMPTY_DRAW, { type: 'load', geometry: g }), false);
    setTouched(false);
    setMethod('draw');
    setTab('new');
    setFitKey((k) => k + 1);
  }
  function resetNew() {
    mutation.reset();
    setForm(EMPTY_FORM);
    applyDraw(EMPTY_DRAW, false);
    setTouched(false);
  }

  function submit(ev: FormEvent) {
    ev.preventDefault();
    if (mutation.isPending) return;                         // no duplicate submissions
    setTouched(true);
    if (Object.keys(errors).length > 0 || draw.active) return;
    const body: RegisterParcelRequest = { parcelId: form.parcelId.trim(), boundaryWkt: form.boundaryWkt.trim() };
    if (form.recordedAreaHa.trim()) body.recordedAreaHa = Number(form.recordedAreaHa);
    if (form.stateName.trim()) body.stateName = form.stateName.trim();
    if (form.districtName.trim()) body.districtName = form.districtName.trim();
    if (form.villageName.trim()) body.villageName = form.villageName.trim();
    if (form.soilType) body.soilType = form.soilType;
    mutation.mutate(body, { onSuccess: () => setFitKey((k) => k + 1) });
  }

  // ── what the map and the info panel show ────────────────────────────────────────────────────────────
  const registered = mutation.isSuccess ? mutation.data : null;
  const registeredGeometry = useMemo(() => (registered ? parseWkt(registered.boundaryWkt).geometry : null), [registered]);
  const apiErr = mutation.error instanceof ApiError ? mutation.error : null;

  let info: ParcelInfo;
  let mapGeometry: ParcelGeometry | null;
  if (tab === 'find' || registered) {
    const p = tab === 'find' ? stored.data ?? null : registered;
    mapGeometry = tab === 'find' ? storedGeometry : registeredGeometry;
    info = { parcelId: p?.parcelId ?? null, village: p?.location.villageName ?? null, district: p?.location.districtName ?? null,
      state: p?.location.stateName ?? null, geometry: mapGeometry, areaHa: p?.geodesicAreaHa ?? null, centroid: p?.centroid ?? null,
      authoritative: true, declaredAreaHa: p?.recordedAreaHa ?? null, validation: p ? { kind: 'stored' } : { kind: 'none' } };
  } else {
    mapGeometry = draftGeometry;
    const textErrors = form.boundaryWkt.trim() && !wktCheck.ok ? wktCheck.errors : [];
    const geomErrors = review?.errors ?? [];
    let validation: ValidationState = { kind: 'none' };
    // details already listed in the form are summarised here rather than repeated
    if (apiErr && (apiErr.status === 400 || apiErr.status === 422)) validation = { kind: 'api-rejected', errors: ['The reasons are listed above the Register button.'] };
    else if (textErrors.length || geomErrors.length) {
      validation = { kind: 'preview-errors', errors: [...geomErrors, ...(textErrors.length ? ['The WKT text needs correcting (see the boundary field).'] : [])] };
    }
    else if (draftGeometry) validation = { kind: 'preview-ok' };
    const declared = Number(form.recordedAreaHa);
    info = { parcelId: form.parcelId.trim() || null, village: form.villageName.trim() || null, district: form.districtName.trim() || null,
      state: form.stateName.trim() || null, geometry: draftGeometry, areaHa: review && !review.errors.length ? review.areaHa : null,
      centroid: draftGeometry && review ? review.centroid : null, authoritative: false,
      declaredAreaHa: form.recordedAreaHa.trim() && Number.isFinite(declared) && declared > 0 ? declared : null, validation };
  }
  const editing = tab === 'new' && !registered;

  return (
    <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-[21rem_minmax(0,1fr)_19rem]">
      {/* left: search and boundary tools */}
      <section aria-label="Parcel tools" className="min-w-0 space-y-4 rounded-xl border border-line bg-panel p-4 shadow-sm xl:max-h-[calc(100vh-11rem)] xl:overflow-y-auto">
        <div role="tablist" aria-label="Parcel task" className="grid grid-cols-2 rounded-lg border border-line-strong bg-surface p-0.5">
          <TabButton active={tab === 'find'} onClick={() => setTab('find')} icon={<Search className="size-4" />}>Find parcel</TabButton>
          {canRegister && <TabButton active={tab === 'new'} onClick={() => setTab('new')} icon={<FilePlus2 className="size-4" />}>New boundary</TabButton>}
        </div>

        {tab === 'find' && (
          <div className="space-y-3">
            <ParcelLookup onSelect={setViewId} initial={viewId} />
            {stored.isFetching && <Spinner label="Loading parcel…" />}
            {stored.isError && (stored.error instanceof ApiError && stored.error.isNotFound
              ? <Alert tone="warning" title="Parcel not registered">No stored parcel has the ID “{viewId}”.</Alert>
              : <ErrorState error={stored.error} onRetry={() => void stored.refetch()} />)}
            {stored.data && (
              <div className="space-y-2 rounded-lg border border-line bg-surface p-3 text-sm">
                <p className="text-ink-soft">Stored boundaries are read-only. To register a corrected or new boundary, start a <strong>new</strong> registration from this one; it needs its own parcel ID.</p>
                <div className="flex flex-wrap gap-2">
                  <ButtonLink size="sm" variant="secondary" to={`/parcels/${encodeURIComponent(stored.data.parcelId)}`}>Open record</ButtonLink>
                  {canRegister && storedGeometry && (
                    <Button size="sm" variant="secondary" icon={<Copy className="size-4" />} onClick={() => startFrom(stored.data!, storedGeometry)}>
                      Use as new boundary
                    </Button>
                  )}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'new' && registered && (
          <div className="space-y-3">
            <div role="status" className="rounded-lg border border-risk-low/25 bg-risk-low-bg px-4 py-3 text-sm">
              <h2 className="flex items-center gap-1.5 font-semibold text-risk-low"><CheckCircle2 className="size-4" aria-hidden />Parcel registered</h2>
              <p className="mt-0.5 text-ink-soft">{registered.parcelId} was validated and stored by the Kshetrapal API.</p>
            </div>
            <p className="text-xs text-ink-muted">
              Registered {formatDateTime(registered.createdAt)}{registered.soilType ? ` · soil ${humanize(registered.soilType)}` : ''}. Area, centroid and
              location are shown in the information panel; the stored boundary is on the map.
            </p>
            <div className="flex flex-wrap gap-2">
              {canAccess(me.data?.roles, 'createAssessment') && (
                <ButtonLink to={`/assessments/new?parcelId=${encodeURIComponent(registered.parcelId)}`} icon={<FilePlus2 className="size-4" />}>Assess this parcel</ButtonLink>
              )}
              <Button variant="secondary" onClick={resetNew}>Register another</Button>
            </div>
          </div>
        )}

        {editing && (
          <form onSubmit={submit} noValidate className="space-y-4" aria-label="Register a parcel">
            <Field label="Parcel ID" required error={show('parcelId')} hint="Land-record or programme identifier, e.g. SYN-PB-LDH-000123">
              {(id, d) => <Input id={id} aria-describedby={d} value={form.parcelId} invalid={!!show('parcelId')} onChange={(e) => set('parcelId')(e.target.value)} maxLength={64} autoComplete="off" />}
            </Field>

            <div>
              <p className="mb-1.5 text-sm font-medium text-ink">Boundary input</p>
              <div role="radiogroup" aria-label="Boundary input method" className="grid grid-cols-2 gap-1 rounded-lg border border-line-strong bg-surface p-0.5">
                <TabButton role="radio" active={method === 'wkt'} onClick={() => setMethod('wkt')} icon={<PenLine className="size-4" />}>Coordinates</TabButton>
                <TabButton role="radio" active={method === 'draw'} onClick={() => setMethod('draw')} icon={<MousePointerClick className="size-4" />}>Draw on map</TabButton>
              </div>
            </div>

            {method === 'draw' && <DrawTools draw={draw} onDraw={onDraw} />}

            <Field label="Boundary (WKT)" required error={show('boundaryWkt')}
              hint={method === 'draw' ? 'Filled in from the shape on the map; you can still edit it.' : 'POLYGON((lon lat, …, first point repeated)). MULTIPOLYGON is also accepted.'}>
              {(id, d) => <Textarea id={id} aria-describedby={d} rows={method === 'draw' ? 3 : 6} value={form.boundaryWkt} invalid={!!show('boundaryWkt')}
                onChange={(e) => onWktChange(e.target.value)} spellCheck={false} className="font-mono text-xs"
                placeholder="POLYGON((75.8501 30.9001, 75.8531 30.9001, 75.8531 30.9026, 75.8501 30.9026, 75.8501 30.9001))" />}
            </Field>
            {form.boundaryWkt.trim() && (
              <div className="text-xs text-ink-muted" aria-live="polite">
                {wktCheck.type ? `${wktCheck.type} · ${wktCheck.vertexCount} vertices` : 'Not recognised as WKT yet'}
                {touched && wktCheck.errors.length > 1 && <ul className="mt-1 list-disc pl-5 text-risk-high">{wktCheck.errors.slice(1).map((e) => <li key={e}>{e}</li>)}</ul>}
              </div>
            )}
            {wktCheck.warnings.map((w) => <Alert key={w} tone="warning">{w}</Alert>)}

            <details className="rounded-lg border border-line" open>
              <summary className="cursor-pointer px-3 py-2 text-sm font-medium text-ink">Parcel details <span className="font-normal text-ink-muted">(optional)</span></summary>
              <div className="space-y-3 border-t border-line p-3">
                <Field label="Recorded area (ha)" error={show('recordedAreaHa')} hint="From the land record. Kept alongside the computed area; never replaces it.">
                  {(id, d) => <Input id={id} aria-describedby={d} inputMode="decimal" value={form.recordedAreaHa} invalid={!!show('recordedAreaHa')} onChange={(e) => set('recordedAreaHa')(e.target.value)} />}
                </Field>
                <Field label="Soil type">
                  {(id) => (
                    <Select id={id} value={form.soilType} onChange={(e) => set('soilType')(e.target.value)}>
                      <option value="">Not specified</option>
                      {SOIL_TYPES.map((s) => <option key={s} value={s}>{humanize(s)}</option>)}
                    </Select>
                  )}
                </Field>
                {(['villageName', 'districtName', 'stateName'] as const).map((k) => (
                  <Field key={k} label={{ stateName: 'State', districtName: 'District', villageName: 'Village' }[k]} error={show(k)}>
                    {(id, d) => <Input id={id} aria-describedby={d} value={form[k]} invalid={!!show(k)} onChange={(e) => set(k)(e.target.value)} maxLength={100} />}
                  </Field>
                ))}
              </div>
            </details>

            {mutation.isError && (
              <ErrorState error={mutation.error} title={apiErr && (apiErr.status === 400 || apiErr.status === 422) ? 'The API rejected the parcel'
                : apiErr?.status === 409 ? 'A parcel with this ID already exists' : 'Registration failed'} />
            )}
            {touched && Object.keys(errors).length > 0 && <Alert tone="error" title="Please correct the highlighted fields." />}
            {touched && draw.active && <Alert tone="warning" title="Finish or cancel the shape you are drawing first." />}
            <p className="text-xs text-ink-muted">The API validates the geometry with PostGIS: valid, non-self-intersecting rings; 0.01–100 ha; at most 10,000 vertices.</p>
            <Button type="submit" className="w-full" loading={mutation.isPending} icon={<MapPinned className="size-4" />}>Register parcel</Button>
          </form>
        )}
      </section>

      {/* centre: map (full width first on tablet) */}
      <div className="order-first min-w-0 md:col-span-2 xl:order-none xl:col-span-1">
        <ParcelMap className="h-[60vh] min-h-[26rem] xl:h-[calc(100vh-11rem)]" geometry={mapGeometry} basemap={layer} onBasemapChange={setLayer}
          draw={editing ? draw : undefined} onDraw={editing ? onDraw : undefined} fitKey={`${tab}:${viewId}:${stored.dataUpdatedAt}:${fitKey}`}
          emptyMessage={tab === 'find' ? 'No parcel selected. Find a parcel by ID to show its boundary.'
            : method === 'draw' ? 'No boundary yet. Choose “Start drawing”, then click the map to place corners.' : 'No boundary yet. Paste WKT coordinates or draw on the map.'} />
      </div>

      {/* right: information and validation */}
      <div className="min-w-0">
        <ParcelInfoPanel info={info} layer={layer} />
      </div>
    </div>
  );
}

function DrawTools({ draw, onDraw }: { draw: DrawState; onDraw: (a: DrawAction) => void }) {
  const drawing = !!draw.active;
  const hasShape = draw.parts.length > 0;
  return (
    <div className="space-y-2 rounded-lg border border-line bg-surface p-3" aria-label="Drawing tools">
      <p className="text-xs text-ink-soft" aria-live="polite">
        {drawing
          ? `Click the map to place corners (${draw.active!.length} placed). Click the first corner, double-click or press Finish to close the shape.`
          : hasShape ? 'Drag a corner to move it. Click a small mid-point to add a corner. Click a corner, then “Delete corner” (or the Delete key) to remove it.'
            : 'Start drawing, then click the map to place each corner of the parcel.'}
      </p>
      <div className="flex flex-wrap gap-1.5">
        {!drawing && !hasShape && <Button size="sm" icon={<PenLine className="size-4" />} onClick={() => onDraw({ type: 'start' })}>Start drawing</Button>}
        {drawing && <>
          <Button size="sm" icon={<CheckCircle2 className="size-4" />} onClick={() => onDraw({ type: 'finish' })} disabled={draw.active!.length < 3}>Finish shape</Button>
          <Button size="sm" variant="secondary" icon={<Undo2 className="size-4" />} onClick={() => onDraw({ type: 'undo' })} disabled={!draw.active!.length}>Undo corner</Button>
          <Button size="sm" variant="ghost" icon={<X className="size-4" />} onClick={() => onDraw({ type: 'cancel' })}>Cancel</Button>
        </>}
        {!drawing && hasShape && <>
          <Button size="sm" variant="secondary" icon={<Trash2 className="size-4" />} onClick={() => onDraw({ type: 'delete' })} disabled={!draw.selected}>Delete corner</Button>
          {draw.parts.length > 1 && (
            <Button size="sm" variant="secondary" icon={<Trash2 className="size-4" />} disabled={!draw.selected}
              title="Removes the part that contains the selected corner" onClick={() => draw.selected && onDraw({ type: 'deletePart', part: draw.selected.part })}>Delete part</Button>
          )}
          <Button size="sm" variant="secondary" icon={<Plus className="size-4" />} onClick={() => onDraw({ type: 'start' })}>Add another part</Button>
          <Button size="sm" variant="ghost" icon={<Eraser className="size-4" />} onClick={() => onDraw({ type: 'clear' })}>Clear and redraw</Button>
        </>}
      </div>
      {draw.notice && <p role="alert" className="text-xs text-risk-medium">{draw.notice}</p>}
    </div>
  );
}

function TabButton({ active, onClick, icon, children, role = 'tab' }: { active: boolean; onClick: () => void; icon: ReactNode; children: ReactNode; role?: 'tab' | 'radio' }) {
  return (
    <button type="button" role={role} aria-selected={role === 'tab' ? active : undefined} aria-checked={role === 'radio' ? active : undefined} onClick={onClick}
      className={cx('inline-flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-sm font-medium', active ? 'bg-panel text-brand-700 shadow-sm' : 'text-ink-soft hover:text-ink')}>
      {icon}{children}
    </button>
  );
}
