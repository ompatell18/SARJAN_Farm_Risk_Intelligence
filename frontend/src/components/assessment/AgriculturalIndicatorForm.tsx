import { ChevronDown, Cloud, CloudDownload, Droplets, Info, Loader2, Route as RouteIcon, Sprout } from 'lucide-react';
import { useState } from 'react';
import {
  CROP_TYPES,
  IRRIGATION_TYPES,
  ROAD_TYPES,
  type CropType,
  type DataMode,
  type IrrigationType,
  type RoadType,
} from '../../api/types';
import { humanize } from '../../lib/format';
import {
  type IndicatorFormState,
  type IndicatorValidation,
} from '../../lib/indicators';
import type { OnlineFetchSummary } from '../../lib/onlineIndicators';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { Alert } from '../ui/Feedback';
import { Field, Input, Select } from '../ui/Form';

interface Props {
  value: IndicatorFormState;
  onChange: (next: IndicatorFormState) => void;
  validation: IndicatorValidation;
  touched?: boolean;
  collapsible?: boolean;
  defaultOpen?: boolean;
  onAutoFillOnline?: () => void;
  onlineLoading?: boolean;
  onlineError?: string | null;
  onlineSummary?: OnlineFetchSummary | null;
  hasBoundary?: boolean;
}

const GROUP_LABEL: Record<string, string> = {
  vegetation: 'Vegetation / NDVI',
  weather_drought: 'Weather & Drought',
  irrigation: 'Irrigation & Water',
  market_access: 'Market & Road Access',
};

export function AgriculturalIndicatorForm({
  value,
  onChange,
  validation,
  touched = false,
  collapsible = false,
  defaultOpen = true,
  onAutoFillOnline,
  onlineLoading = false,
  onlineError = null,
  onlineSummary = null,
  hasBoundary = false,
}: Props) {
  const [open, setOpen] = useState(() => (collapsible ? defaultOpen : true));
  const isOpen = collapsible ? open : true;
  const err = (key: string) => (touched ? validation.errors[key] : undefined);
  const setMode = (dataMode: DataMode) => onChange({ ...value, dataMode });

  const updateVeg = (idx: number, patch: Partial<IndicatorFormState['vegetation'][number]>) => {
    const vegetation = value.vegetation.map((row, i) => (i === idx ? { ...row, ...patch } : row));
    onChange({ ...value, vegetation });
  };

  const updateWeather = (idx: number, patch: Partial<IndicatorFormState['weather'][number]>) => {
    const weather = value.weather.map((row, i) => (i === idx ? { ...row, ...patch } : row));
    onChange({ ...value, weather });
  };

  const copyFirstVegToAll = () => {
    const first = value.vegetation[0];
    if (!first) return;
    onChange({
      ...value,
      vegetation: value.vegetation.map((row) => ({
        ...row,
        ndviMean: first.ndviMean,
        ndviMin: first.ndviMin,
        ndviMax: first.ndviMax,
        ndviStd: first.ndviStd,
        cropType: first.cropType,
      })),
    });
  };

  const copyFirstWeatherToAll = () => {
    const first = value.weather[0];
    if (!first) return;
    onChange({
      ...value,
      weather: value.weather.map((row) => ({
        ...row,
        rainfallMm: first.rainfallMm,
        rainfallNormalMm: first.rainfallNormalMm,
        tmaxMeanC: first.tmaxMeanC,
        tmaxAnomalyC: first.tmaxAnomalyC,
        heatStressDays: first.heatStressDays,
        droughtIndex: first.droughtIndex,
      })),
    });
  };

  return (
    <section aria-labelledby="ag-indicators-heading" className="space-y-4 rounded-lg border border-line bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          {collapsible ? (
            <button
              type="button"
              id="ag-indicators-heading"
              aria-expanded={isOpen}
              onClick={() => setOpen((prev) => !prev)}
              className="group flex items-center gap-2 text-left text-sm font-semibold text-ink hover:text-brand-700"
            >
              <Sprout className="size-4 text-brand-700" aria-hidden />
              <span>Agricultural indicators &amp; data mode</span>
              <ChevronDown
                className={`size-4 text-ink-muted transition-transform duration-200 group-hover:text-brand-700 ${isOpen ? 'rotate-180' : ''}`}
                aria-hidden
              />
            </button>
          ) : (
            <h3 id="ag-indicators-heading" className="flex items-center gap-2 text-sm font-semibold text-ink">
              <Sprout className="size-4 text-brand-700" aria-hidden />
              Agricultural indicators &amp; data mode
            </h3>
          )}
          <p className="mt-0.5 text-xs text-ink-soft">
            Newly registered parcels require supplied agricultural observations to compute all 59 model features.
            Missing groups are never imputed or filled with zero.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {value.dataMode !== 'SYNTHETIC_DEMONSTRATION' && onAutoFillOnline && (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              disabled={!hasBoundary || onlineLoading}
              onClick={onAutoFillOnline}
              icon={onlineLoading
                ? <Loader2 className="size-3.5 animate-spin" aria-hidden />
                : <CloudDownload className="size-3.5" aria-hidden />}
            >
              {onlineLoading
                ? 'Fetching 5-year online data…'
                : onlineSummary
                  ? 'Re-fetch 5-year online data'
                  : 'Fetch 5-year online data'}
            </Button>
          )}
          {value.dataMode === 'SYNTHETIC_DEMONSTRATION' ? (
            <Badge tone="medium">Synthetic demonstration data</Badge>
          ) : (
            <Badge tone={validation.missingGroups.length === 0 ? 'low' : 'info'}>
              {validation.availableGroups.length}/4 groups user-supplied
            </Badge>
          )}
          {collapsible && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              aria-expanded={isOpen}
              aria-label={isOpen ? 'Collapse agricultural indicators' : 'Expand agricultural indicators'}
              onClick={() => setOpen((prev) => !prev)}
              icon={<ChevronDown className={`size-4 transition-transform duration-200 ${isOpen ? 'rotate-180' : ''}`} aria-hidden />}
            >
              {isOpen ? 'Hide' : 'Open'}
            </Button>
          )}
        </div>
      </div>

      {isOpen && (
        <>

      {/* Data Mode & Provenance */}
      <div className="grid gap-4 md:grid-cols-3">
        <Field label="Data mode" hint="Select how agricultural indicators are sourced for this assessment.">
          {(id) => (
            <Select id={id} value={value.dataMode} onChange={(e) => setMode(e.target.value as DataMode)}>
              <option value="REAL_SUPPLIED">Real / User-Supplied Observations</option>
              <option value="SYNTHETIC_DEMONSTRATION">Synthetic Demonstration Mode (SYN-* parcels)</option>
              <option value="AUTO">Auto-detect (supplied or synthetic fallback)</option>
            </Select>
          )}
        </Field>
        {value.dataMode !== 'SYNTHETIC_DEMONSTRATION' && (
          <>
            <Field label="Observation date" error={err('observationDate')} hint="ISO date (YYYY-MM-DD)">
              {(id, d) => (
                <Input
                  id={id}
                  aria-describedby={d}
                  placeholder="2023-11-15"
                  value={value.observationDate}
                  invalid={!!err('observationDate')}
                  onChange={(e) => onChange({ ...value, observationDate: e.target.value })}
                />
              )}
            </Field>
            <Field label="Data source" hint="Origin of supplied observations (unverified by Kshetrapal)">
              {(id, d) => (
                <Input
                  id={id}
                  aria-describedby={d}
                  value={value.dataSource}
                  onChange={(e) => onChange({ ...value, dataSource: e.target.value })}
                />
              )}
            </Field>
          </>
        )}
      </div>

      {/* Online 5-year auto-fill status */}
      {value.dataMode !== 'SYNTHETIC_DEMONSTRATION' && onlineLoading && (
        <Alert tone="info" title="Fetching 5-year historical data for selected boundary…">
          Querying Open-Meteo ERA5 (2019–2023), NASA MODIS NDVI, and OpenStreetMap roads &amp; waterways.
        </Alert>
      )}
      {value.dataMode !== 'SYNTHETIC_DEMONSTRATION' && !onlineLoading && onlineError && (
        <Alert tone="warning" title="Online 5-year data fetch failed">
          {onlineError}
        </Alert>
      )}
      {value.dataMode !== 'SYNTHETIC_DEMONSTRATION' && !onlineLoading && !onlineError && onlineSummary && (
        <Alert tone="info" title="Auto-filled from 5-year online boundary data">
          <p>Sources: {onlineSummary.sources.join(' · ')}.</p>
          {onlineSummary.warnings.length > 0 && (
            <p className="mt-1 text-ink-soft">{onlineSummary.warnings.join(' ')}</p>
          )}
        </Alert>
      )}

      {/* Data Availability Status */}
      {value.dataMode === 'SYNTHETIC_DEMONSTRATION' ? (
        <Alert tone="warning" title="Synthetic demonstration mode selected">
          Indicators will be loaded from the Phase 2 synthetic dataset for existing <code>SYN-*</code> parcels.
          Supplied observations are disabled so synthetic records cannot be silently overridden.
        </Alert>
      ) : (
        <div className="rounded-md border border-line bg-panel p-3 text-xs">
          <div className="flex flex-wrap items-center gap-2 font-medium text-ink">
            <Info className="size-3.5 text-brand-700" aria-hidden />
            <span>Data availability status:</span>
            <span className="text-ink-soft">Verified external observations: None configured</span>
            <span>·</span>
            <span className="text-ink-soft">
              User-supplied: {validation.availableGroups.map((g) => GROUP_LABEL[g] ?? g).join(', ') || 'None yet'}
            </span>
            {validation.missingGroups.length > 0 && (
              <>
                <span>·</span>
                <span className="text-risk-medium">
                  Missing: {validation.missingGroups.map((g) => GROUP_LABEL[g] ?? g).join(', ')}
                </span>
              </>
            )}
          </div>
          {validation.missingGroups.length > 0 && (
            <p className="mt-1 text-ink-muted">
              Submitting with missing indicator groups will return a <code>partially_available</code> assessment
              without a risk score.
            </p>
          )}
        </div>
      )}

      {value.dataMode !== 'SYNTHETIC_DEMONSTRATION' && (
        <div className="space-y-5">
          {/* A. Vegetation & Crop History */}
          <div className="space-y-2 rounded-md border border-line bg-panel p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink">
                <Sprout className="size-3.5 text-brand-700" aria-hidden />
                A. Vegetation &amp; Crop Observations (5 history seasons)
              </h4>
              <Button type="button" size="sm" variant="ghost" onClick={copyFirstVegToAll}>
                Copy 1st season to all 5
              </Button>
            </div>
            <div className="space-y-2">
              {value.vegetation.map((row, idx) => (
                <div key={row.seasonId} className="grid gap-2 border-t border-line/60 pt-2 sm:grid-cols-6">
                  <div className="flex items-center text-xs font-medium text-ink">{row.seasonId}</div>
                  <Field label="NDVI mean" error={err(`veg.${row.seasonId}.ndviMean`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="0.45" value={row.ndviMean}
                        invalid={!!err(`veg.${row.seasonId}.ndviMean`)}
                        onChange={(e) => updateVeg(idx, { ndviMean: e.target.value })} />
                    )}
                  </Field>
                  <Field label="NDVI min" error={err(`veg.${row.seasonId}.ndviMin`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="0.20" value={row.ndviMin}
                        invalid={!!err(`veg.${row.seasonId}.ndviMin`)}
                        onChange={(e) => updateVeg(idx, { ndviMin: e.target.value })} />
                    )}
                  </Field>
                  <Field label="NDVI max" error={err(`veg.${row.seasonId}.ndviMax`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="0.70" value={row.ndviMax}
                        invalid={!!err(`veg.${row.seasonId}.ndviMax`)}
                        onChange={(e) => updateVeg(idx, { ndviMax: e.target.value })} />
                    )}
                  </Field>
                  <Field label="NDVI std" error={err(`veg.${row.seasonId}.ndviStd`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="0.12" value={row.ndviStd}
                        invalid={!!err(`veg.${row.seasonId}.ndviStd`)}
                        onChange={(e) => updateVeg(idx, { ndviStd: e.target.value })} />
                    )}
                  </Field>
                  <Field label="Crop">
                    {(id) => (
                      <Select id={id} value={row.cropType}
                        onChange={(e) => updateVeg(idx, { cropType: e.target.value as CropType | '' })}>
                        <option value="">Select…</option>
                        {CROP_TYPES.map((c) => <option key={c} value={c}>{humanize(c)}</option>)}
                      </Select>
                    )}
                  </Field>
                </div>
              ))}
            </div>
          </div>

          {/* B & C. Weather & Drought */}
          <div className="space-y-2 rounded-md border border-line bg-panel p-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink">
                <Cloud className="size-3.5 text-brand-700" aria-hidden />
                B &amp; C. Weather &amp; Drought Observations (mm, °C, 5 seasons)
              </h4>
              <Button type="button" size="sm" variant="ghost" onClick={copyFirstWeatherToAll}>
                Copy 1st season to all 5
              </Button>
            </div>
            <div className="space-y-2">
              {value.weather.map((row, idx) => (
                <div key={row.seasonId} className="grid gap-2 border-t border-line/60 pt-2 sm:grid-cols-7">
                  <div className="flex items-center text-xs font-medium text-ink">{row.seasonId}</div>
                  <Field label="Rain (mm)" error={err(`weather.${row.seasonId}.rainfallMm`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="600" value={row.rainfallMm}
                        invalid={!!err(`weather.${row.seasonId}.rainfallMm`)}
                        onChange={(e) => updateWeather(idx, { rainfallMm: e.target.value })} />
                    )}
                  </Field>
                  <Field label="Normal (mm)" error={err(`weather.${row.seasonId}.rainfallNormalMm`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="650" value={row.rainfallNormalMm}
                        invalid={!!err(`weather.${row.seasonId}.rainfallNormalMm`)}
                        onChange={(e) => updateWeather(idx, { rainfallNormalMm: e.target.value })} />
                    )}
                  </Field>
                  <Field label="Tmax (°C)" error={err(`weather.${row.seasonId}.tmaxMeanC`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="32.5" value={row.tmaxMeanC}
                        invalid={!!err(`weather.${row.seasonId}.tmaxMeanC`)}
                        onChange={(e) => updateWeather(idx, { tmaxMeanC: e.target.value })} />
                    )}
                  </Field>
                  <Field label="Tmax anom" error={err(`weather.${row.seasonId}.tmaxAnomalyC`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="0.5" value={row.tmaxAnomalyC}
                        invalid={!!err(`weather.${row.seasonId}.tmaxAnomalyC`)}
                        onChange={(e) => updateWeather(idx, { tmaxAnomalyC: e.target.value })} />
                    )}
                  </Field>
                  <Field label="Heat days" error={err(`weather.${row.seasonId}.heatStressDays`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="12" value={row.heatStressDays}
                        invalid={!!err(`weather.${row.seasonId}.heatStressDays`)}
                        onChange={(e) => updateWeather(idx, { heatStressDays: e.target.value })} />
                    )}
                  </Field>
                  <Field label="Drought idx" error={err(`weather.${row.seasonId}.droughtIndex`)}>
                    {(id) => (
                      <Input id={id} inputMode="decimal" placeholder="0.4" value={row.droughtIndex}
                        invalid={!!err(`weather.${row.seasonId}.droughtIndex`)}
                        onChange={(e) => updateWeather(idx, { droughtIndex: e.target.value })} />
                    )}
                  </Field>
                </div>
              ))}
            </div>
          </div>

          {/* D. Irrigation & Water Availability */}
          <div className="space-y-3 rounded-md border border-line bg-panel p-3">
            <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink">
              <Droplets className="size-3.5 text-brand-700" aria-hidden />
              D. Irrigation &amp; Water Availability
            </h4>
            <div className="grid gap-3 md:grid-cols-3">
              <Field label="Irrigation type" error={err('irrigationType')}>
                {(id) => (
                  <Select
                    id={id}
                    value={value.irrigationType}
                    onChange={(e) => {
                      const t = e.target.value as IrrigationType | '';
                      onChange({
                        ...value,
                        irrigationType: t,
                        irrigationAvailable: t !== '' && t !== 'NONE',
                        irrigationReliability: t === 'NONE' ? '0' : value.irrigationReliability,
                        irrigatedAreaFraction: t === 'NONE' ? '0' : value.irrigatedAreaFraction,
                      });
                    }}
                  >
                    <option value="">Not specified</option>
                    {IRRIGATION_TYPES.map((t) => <option key={t} value={t}>{humanize(t)}</option>)}
                  </Select>
                )}
              </Field>
              <Field label="Reliability (0–1)" error={err('irrigationReliability')}>
                {(id) => (
                  <Input id={id} inputMode="decimal" placeholder="0.80" value={value.irrigationReliability}
                    invalid={!!err('irrigationReliability')}
                    onChange={(e) => onChange({ ...value, irrigationReliability: e.target.value })} />
                )}
              </Field>
              <Field label="Irrigated fraction (0–1)" error={err('irrigatedAreaFraction')}>
                {(id) => (
                  <Input id={id} inputMode="decimal" placeholder="0.90" value={value.irrigatedAreaFraction}
                    invalid={!!err('irrigatedAreaFraction')}
                    onChange={(e) => onChange({ ...value, irrigatedAreaFraction: e.target.value })} />
                )}
              </Field>
              <Field label="Water availability index (0–1)" error={err('waterAvailabilityIndex')}
                hint="Optional; derived from irrigation & rainfall if omitted.">
                {(id) => (
                  <Input id={id} inputMode="decimal" placeholder="0.72" value={value.waterAvailabilityIndex}
                    invalid={!!err('waterAvailabilityIndex')}
                    onChange={(e) => onChange({ ...value, waterAvailabilityIndex: e.target.value })} />
                )}
              </Field>
              <Field label="Irrigation source" hint="Optional (e.g. canal registry, borewell survey)">
                {(id) => (
                  <Input id={id} value={value.irrigationSource}
                    onChange={(e) => onChange({ ...value, irrigationSource: e.target.value })} />
                )}
              </Field>
            </div>
          </div>

          {/* E. Market & Road Accessibility */}
          <div className="space-y-3 rounded-md border border-line bg-panel p-3">
            <h4 className="flex items-center gap-1.5 text-xs font-semibold uppercase tracking-wider text-ink">
              <RouteIcon className="size-3.5 text-brand-700" aria-hidden />
              E. Market &amp; Road Accessibility
            </h4>
            <div className="grid gap-3 md:grid-cols-4">
              <Field label="Distance to market (km)" error={err('distanceToMarketKm')}>
                {(id) => (
                  <Input id={id} inputMode="decimal" placeholder="8.5" value={value.distanceToMarketKm}
                    invalid={!!err('distanceToMarketKm')}
                    onChange={(e) => onChange({ ...value, distanceToMarketKm: e.target.value })} />
                )}
              </Field>
              <Field label="Distance to paved road (km)" error={err('distanceToPavedRoadKm')}>
                {(id) => (
                  <Input id={id} inputMode="decimal" placeholder="2.0" value={value.distanceToPavedRoadKm}
                    invalid={!!err('distanceToPavedRoadKm')}
                    onChange={(e) => onChange({ ...value, distanceToPavedRoadKm: e.target.value })} />
                )}
              </Field>
              <Field label="Road surface type" error={err('roadType')}>
                {(id) => (
                  <Select id={id} value={value.roadType}
                    onChange={(e) => onChange({ ...value, roadType: e.target.value as RoadType | '' })}>
                    <option value="">Select…</option>
                    {ROAD_TYPES.map((r) => <option key={r} value={r}>{humanize(r)}</option>)}
                  </Select>
                )}
              </Field>
              <Field label="Distance method" hint="Model requires road_network">
                {(id) => (
                  <Select id={id} value={value.distanceToMarketMethod}
                    onChange={(e) => onChange({ ...value, distanceToMarketMethod: e.target.value as 'road_network' | 'straight_line' })}>
                    <option value="road_network">Road network</option>
                    <option value="straight_line">Straight line</option>
                  </Select>
                )}
              </Field>
            </div>
          </div>
        </div>
      )}
        </>
      )}
    </section>
  );
}
