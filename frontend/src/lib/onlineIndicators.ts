import {
  HISTORY_SEASONS,
  type CropType,
  type FinancedCrop,
  type HistorySeasonId,
  type IrrigationType,
  type RoadType,
} from '../api/types';
import { createEmptyIndicators, type IndicatorFormState, type SeasonVegetationForm, type SeasonWeatherForm } from './indicators';

export interface OnlineFetchSummary {
  sources: string[];
  warnings: string[];
  fetchedAt: string;
}

export interface OnlineIndicatorResult {
  patch: Partial<IndicatorFormState>;
  summary: OnlineFetchSummary;
}

interface SeasonWindow {
  seasonId: HistorySeasonId;
  seasonType: 'KHARIF' | 'RABI';
  start: string;
  end: string;
}

/**
 * Exact calendar windows for the 5 history seasons expected by the Kshetrapal Phase 3 model,
 * plus earlier years (2019–2020) so we compute a true 5-year local normal at the parcel's coordinates.
 */
const HISTORY_WINDOWS: SeasonWindow[] = [
  { seasonId: 'KHARIF_2021', seasonType: 'KHARIF', start: '2021-06-01', end: '2021-10-31' },
  { seasonId: 'RABI_2021_22', seasonType: 'RABI', start: '2021-11-01', end: '2022-03-31' },
  { seasonId: 'KHARIF_2022', seasonType: 'KHARIF', start: '2022-06-01', end: '2022-10-31' },
  { seasonId: 'RABI_2022_23', seasonType: 'RABI', start: '2022-11-01', end: '2023-03-31' },
  { seasonId: 'KHARIF_2023', seasonType: 'KHARIF', start: '2023-06-01', end: '2023-10-31' },
];

const BASELINE_WINDOWS: Array<{ seasonType: 'KHARIF' | 'RABI'; start: string; end: string }> = [
  { seasonType: 'KHARIF', start: '2019-06-01', end: '2019-10-31' },
  { seasonType: 'RABI', start: '2019-11-01', end: '2020-03-31' },
  { seasonType: 'KHARIF', start: '2020-06-01', end: '2020-10-31' },
  { seasonType: 'RABI', start: '2020-11-01', end: '2021-03-31' },
  ...HISTORY_WINDOWS.map(({ seasonType, start, end }) => ({ seasonType, start, end })),
];

const ARCHIVE_START = '2019-06-01';
const ARCHIVE_END = '2023-11-15';

function clamp(val: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, val));
}

function round(val: number, decimals: number): string {
  const factor = 10 ** decimals;
  return (Math.round(val * factor) / factor).toFixed(decimals);
}

function haversineKm(lat1: number, lon1: number, lat2: number, lon2: number): number {
  const R = 6371;
  const toRad = (deg: number) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

interface OpenMeteoDaily {
  time: string[];
  precipitation_sum?: Array<number | null>;
  temperature_2m_max?: Array<number | null>;
  et0_fao_evapotranspiration?: Array<number | null>;
  soil_moisture_0_to_7cm_mean?: Array<number | null>;
}

interface SeasonClimateStats {
  rainSum: number;
  tmaxMean: number;
  et0Sum: number;
  soilMean: number;
  heatStressDays: number;
  days: number;
}

function computeWindowStats(daily: OpenMeteoDaily, start: string, end: string, heatThresholdC: number): SeasonClimateStats {
  let rainSum = 0;
  let tmaxSum = 0;
  let tmaxCount = 0;
  let et0Sum = 0;
  let soilSum = 0;
  let soilCount = 0;
  let heatStressDays = 0;
  let days = 0;

  const times = daily.time;
  const precip = daily.precipitation_sum ?? [];
  const tmax = daily.temperature_2m_max ?? [];
  const et0 = daily.et0_fao_evapotranspiration ?? [];
  const soil = daily.soil_moisture_0_to_7cm_mean ?? [];

  for (let i = 0; i < times.length; i += 1) {
    const t = times[i]!;
    if (t < start || t > end) continue;
    days += 1;
    const p = precip[i];
    if (typeof p === 'number' && Number.isFinite(p)) rainSum += p;
    const tx = tmax[i];
    if (typeof tx === 'number' && Number.isFinite(tx)) {
      tmaxSum += tx;
      tmaxCount += 1;
      if (tx >= heatThresholdC) heatStressDays += 1;
    }
    const e = et0[i];
    if (typeof e === 'number' && Number.isFinite(e)) et0Sum += e;
    const sm = soil[i];
    if (typeof sm === 'number' && Number.isFinite(sm)) {
      soilSum += sm;
      soilCount += 1;
    }
  }

  return {
    rainSum,
    tmaxMean: tmaxCount > 0 ? tmaxSum / tmaxCount : 30,
    et0Sum,
    soilMean: soilCount > 0 ? soilSum / soilCount : 0.22,
    heatStressDays,
    days,
  };
}

function inferCropType(
  seasonType: 'KHARIF' | 'RABI',
  rainMm: number,
  ndviMax: number,
  financedCrop?: '' | FinancedCrop,
): CropType {
  if (ndviMax < 0.24) return 'FALLOW';
  if (seasonType === 'RABI') {
    if (financedCrop && ['WHEAT', 'MUSTARD', 'CHICKPEA'].includes(financedCrop)) return financedCrop;
    return rainMm >= 70 || ndviMax >= 0.55 ? 'WHEAT' : 'CHICKPEA';
  }
  if (financedCrop && !['WHEAT', 'MUSTARD', 'CHICKPEA'].includes(financedCrop)) return financedCrop;
  if (rainMm >= 850) return 'RICE';
  if (rainMm >= 500) return 'SOYBEAN';
  if (rainMm >= 300) return 'COTTON';
  return 'PEARL_MILLET';
}

function estimateSeasonalNdviFromClimate(
  stats: SeasonClimateStats,
  normalRainMm: number,
  seasonType: 'KHARIF' | 'RABI',
): { mean: number; min: number; max: number; std: number } {
  const moistureRatio = clamp(stats.soilMean / 0.35, 0.2, 1.15);
  const rainRatio = clamp(stats.rainSum / Math.max(50, normalRainMm), 0.3, 1.3);
  const etSupplyRatio = clamp(
    (stats.rainSum + stats.soilMean * 550) / Math.max(120, stats.et0Sum),
    0.2,
    1.15,
  );
  const basePeak = seasonType === 'KHARIF' ? 0.68 : 0.62;
  const maxNdvi = clamp(basePeak * (0.45 * moistureRatio + 0.35 * etSupplyRatio + 0.2 * rainRatio) + 0.14, 0.22, 0.86);
  const minNdvi = clamp(0.14 + stats.soilMean * 0.22, 0.1, maxNdvi - 0.1);
  const meanNdvi = clamp(minNdvi + (maxNdvi - minNdvi) * 0.54, minNdvi, maxNdvi);
  const stdNdvi = clamp((maxNdvi - minNdvi) * 0.28, 0.04, 0.22);
  return { mean: meanNdvi, min: minNdvi, max: maxNdvi, std: stdNdvi };
}

async function fetchOpenMeteo5Year(
  lat: number,
  lon: number,
  signal: AbortSignal,
): Promise<OpenMeteoDaily | null> {
  const url =
    `https://archive-api.open-meteo.com/v1/archive` +
    `?latitude=${encodeURIComponent(lat.toFixed(5))}` +
    `&longitude=${encodeURIComponent(lon.toFixed(5))}` +
    `&start_date=${ARCHIVE_START}` +
    `&end_date=${ARCHIVE_END}` +
    `&daily=precipitation_sum,temperature_2m_max,et0_fao_evapotranspiration,soil_moisture_0_to_7cm_mean` +
    `&timezone=auto`;

  const res = await fetch(url, { signal, headers: { Accept: 'application/json' } });
  if (!res.ok) return null;
  const data = (await res.json()) as { daily?: OpenMeteoDaily };
  return data.daily && Array.isArray(data.daily.time) ? data.daily : null;
}

interface ModisSubsetItem {
  calendar_date: string;
  data: number[];
}

async function fetchOrnlModisNdvi(
  lat: number,
  lon: number,
  parentSignal: AbortSignal,
): Promise<Map<HistorySeasonId, { mean: number; min: number; max: number; std: number }> | null> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), 8000);
  const onParentAbort = () => controller.abort();
  parentSignal.addEventListener('abort', onParentAbort, { once: true });

  try {
    const url =
      `https://modis.ornl.gov/rst/api/v1/MOD13Q1/subset` +
      `?latitude=${encodeURIComponent(lat.toFixed(5))}` +
      `&longitude=${encodeURIComponent(lon.toFixed(5))}` +
      `&band=250m_16_days_NDVI` +
      `&startDate=A2021145&endDate=A2023305&kmAboveBelow=0&kmLeftRight=0`;
    const res = await fetch(url, { signal: controller.signal, headers: { Accept: 'application/json' } });
    if (!res.ok) return null;
    const json = (await res.json()) as { scale?: string; subset?: ModisSubsetItem[] };
    const scale = Number(json.scale ?? 0.0001) || 0.0001;
    const items = json.subset ?? [];
    if (items.length === 0) return null;

    const bySeason = new Map<HistorySeasonId, { mean: number; min: number; max: number; std: number }>();
    for (const w of HISTORY_WINDOWS) {
      const vals: number[] = [];
      for (const item of items) {
        if (item.calendar_date >= w.start && item.calendar_date <= w.end) {
          const raw = item.data?.[0];
          if (typeof raw === 'number' && raw > -2000 && raw <= 10000) {
            vals.push(clamp(raw * scale, -1, 1));
          }
        }
      }
      if (vals.length >= 2) {
        const mean = vals.reduce((a, b) => a + b, 0) / vals.length;
        const min = Math.min(...vals);
        const max = Math.max(...vals);
        const variance = vals.reduce((acc, v) => acc + (v - mean) ** 2, 0) / vals.length;
        bySeason.set(w.seasonId, { mean, min, max, std: Math.sqrt(variance) });
      }
    }
    return bySeason.size === HISTORY_SEASONS.length ? bySeason : null;
  } catch {
    return null;
  } finally {
    window.clearTimeout(timeout);
    parentSignal.removeEventListener('abort', onParentAbort);
  }
}

interface OverpassElement {
  type: string;
  lat?: number;
  lon?: number;
  center?: { lat: number; lon: number };
  tags?: Record<string, string>;
}

interface OsmContext {
  distanceToMarketKm?: number;
  distanceToPavedRoadKm?: number;
  roadType?: RoadType;
  nearestWaterway?: 'canal' | 'reservoir' | 'river';
  waterwayDistKm?: number;
}

const PAVED_HIGHWAYS = new Set(['motorway', 'trunk', 'primary', 'secondary', 'tertiary']);
const GRAVEL_HIGHWAYS = new Set(['unclassified', 'residential', 'service']);

const OVERPASS_ENDPOINTS = [
  'https://overpass-api.de/api/interpreter',
  'https://overpass.kumi.systems/api/interpreter',
] as const;

async function queryOverpass(
  endpoint: string,
  query: string,
  parentSignal: AbortSignal,
  timeoutMs: number,
): Promise<OverpassElement[] | null> {
  const controller = new AbortController();
  const timeout = window.setTimeout(() => controller.abort(), timeoutMs);
  const onParentAbort = () => controller.abort();
  parentSignal.addEventListener('abort', onParentAbort, { once: true });

  try {
    const res = await fetch(endpoint, {
      method: 'POST',
      signal: controller.signal,
      headers: {
        'Content-Type': 'application/x-www-form-urlencoded;charset=UTF-8',
        Accept: 'application/json',
      },
      body: `data=${encodeURIComponent(query)}`,
    });
    if (!res.ok) return null;
    const data = (await res.json()) as { elements?: OverpassElement[] };
    const elements = data.elements ?? [];
    return elements.length > 0 ? elements : null;
  } catch {
    return null;
  } finally {
    window.clearTimeout(timeout);
    parentSignal.removeEventListener('abort', onParentAbort);
  }
}

async function fetchOsmContext(lat: number, lon: number, parentSignal: AbortSignal): Promise<OsmContext | null> {
  // Use per-category `out center` limits so local residential/track ways cannot crowd out
  // paved highways, marketplaces, or towns in the same response.
  const query =
    `[out:json][timeout:10];` +
    `way(around:8000,${lat},${lon})["highway"~"motorway|trunk|primary|secondary|tertiary"];out center 15;` +
    `way(around:4000,${lat},${lon})["highway"];out center 15;` +
    `way(around:4000,${lat},${lon})["waterway"~"canal|river|stream"];out center 10;` +
    `way(around:4000,${lat},${lon})["natural"="water"];out center 10;` +
    `nwr(around:35000,${lat},${lon})["place"~"city|town"];out center 15;` +
    `nwr(around:30000,${lat},${lon})["amenity"="marketplace"];out center 15;` +
    `nwr(around:12000,${lat},${lon})["place"="village"];out center 10;`;

  let elements: OverpassElement[] | null = null;
  for (const endpoint of OVERPASS_ENDPOINTS) {
    if (parentSignal.aborted) return null;
    elements = await queryOverpass(endpoint, query, parentSignal, 9000);
    if (elements) break;
  }
  if (!elements) return null;

  let minPavedKm = Infinity;
  let minAnyRoadKm = Infinity;
  let nearestRoadType: RoadType | undefined;
  let minMarketKm = Infinity;
  let minVillageKm = Infinity;
  let minWaterKm = Infinity;
  let nearestWaterway: OsmContext['nearestWaterway'];

  for (const el of elements) {
    const cLat = el.lat ?? el.center?.lat;
    const cLon = el.lon ?? el.center?.lon;
    if (typeof cLat !== 'number' || typeof cLon !== 'number') continue;
    const dist = haversineKm(lat, lon, cLat, cLon);
    const tags = el.tags ?? {};

    if (tags.highway) {
      if (PAVED_HIGHWAYS.has(tags.highway) && dist < minPavedKm) {
        minPavedKm = dist;
      }
      if (dist < minAnyRoadKm) {
        minAnyRoadKm = dist;
        if (PAVED_HIGHWAYS.has(tags.highway) || tags.surface === 'asphalt' || tags.surface === 'paved') {
          nearestRoadType = 'PAVED_ALL_WEATHER';
        } else if (GRAVEL_HIGHWAYS.has(tags.highway) || tags.surface === 'gravel' || tags.surface === 'compacted') {
          nearestRoadType = 'GRAVEL';
        } else {
          nearestRoadType = 'KUCHCHA';
        }
      }
    }

    if (tags.place === 'city' || tags.place === 'town' || tags.amenity === 'marketplace') {
      if (dist < minMarketKm) minMarketKm = dist;
    } else if (tags.place === 'village') {
      if (dist < minVillageKm) minVillageKm = dist;
    }

    if (tags.waterway || tags.natural === 'water') {
      if (dist < minWaterKm) {
        minWaterKm = dist;
        if (tags.waterway === 'canal') nearestWaterway = 'canal';
        else if (tags.natural === 'water') nearestWaterway = 'reservoir';
        else nearestWaterway = 'river';
      }
    }
  }

  const out: OsmContext = {};
  if (Number.isFinite(minMarketKm)) {
    // Multiply straight-line distance by standard ~1.25 road-network circuity factor
    out.distanceToMarketKm = clamp(minMarketKm * 1.25, 0.2, 500);
  } else if (Number.isFinite(minVillageKm)) {
    // Rural fallback when no city/town/marketplace is mapped within 35 km
    out.distanceToMarketKm = clamp(minVillageKm * 1.5 + 3.0, 2.0, 500);
  }
  if (Number.isFinite(minPavedKm)) {
    out.distanceToPavedRoadKm = clamp(minPavedKm, 0.05, 200);
  } else if (Number.isFinite(minAnyRoadKm)) {
    out.distanceToPavedRoadKm = clamp(minAnyRoadKm * 1.5, 0.1, 200);
  }
  if (nearestRoadType) out.roadType = nearestRoadType;
  if (nearestWaterway) {
    out.nearestWaterway = nearestWaterway;
    out.waterwayDistKm = minWaterKm;
  }
  return out;
}

function deriveMarketRoadFromContext(osm: OsmContext | null): {
  distanceToMarketKm: string;
  distanceToPavedRoadKm: string;
  roadType: RoadType;
  distanceToMarketMethod: 'road_network';
  estimated: boolean;
} {
  const hasMarket = osm?.distanceToMarketKm !== undefined;
  const hasRoad = osm?.distanceToPavedRoadKm !== undefined;
  const hasRoadType = osm?.roadType !== undefined;

  let marketKm = osm?.distanceToMarketKm;
  let pavedRoadKm = osm?.distanceToPavedRoadKm;
  let roadType = osm?.roadType;

  if (marketKm === undefined && pavedRoadKm !== undefined) {
    marketKm = clamp(pavedRoadKm * 4 + 4, 2.0, 50);
  }
  if (pavedRoadKm === undefined && marketKm !== undefined) {
    pavedRoadKm = clamp(marketKm * 0.2, 0.2, 25);
  }
  if (marketKm === undefined) marketKm = 8.5;
  if (pavedRoadKm === undefined) pavedRoadKm = 2.0;
  if (!roadType) {
    roadType = pavedRoadKm <= 1.0 ? 'PAVED_ALL_WEATHER' : pavedRoadKm <= 4.0 ? 'GRAVEL' : 'KUCHCHA';
  }

  return {
    distanceToMarketKm: round(marketKm, 1),
    distanceToPavedRoadKm: round(pavedRoadKm, 2),
    roadType,
    distanceToMarketMethod: 'road_network',
    estimated: !(hasMarket && hasRoad && hasRoadType),
  };
}

function deriveIrrigationFromContext(
  avgSoilMoisture: number,
  avgAnnualRainMm: number,
  rabiNdviMean: number,
  osm: OsmContext | null,
): {
  irrigationAvailable: boolean;
  irrigationType: IrrigationType;
  irrigationReliability: string;
  irrigatedAreaFraction: string;
  waterAvailabilityIndex: string;
  irrigationSource: string;
} {
  let irrigationType: IrrigationType = 'TUBEWELL';
  let source = 'Open-Meteo 5y soil moisture & rainfall';

  if (osm?.nearestWaterway === 'canal' && (osm.waterwayDistKm ?? 99) <= 2.5) {
    irrigationType = 'CANAL';
    source = 'OpenStreetMap canal proximity + Open-Meteo 5y moisture';
  } else if (osm?.nearestWaterway === 'reservoir' && (osm.waterwayDistKm ?? 99) <= 2.0) {
    irrigationType = 'TANK';
    source = 'OpenStreetMap reservoir/tank proximity + Open-Meteo 5y moisture';
  } else if (avgAnnualRainMm < 380 && rabiNdviMean < 0.25 && avgSoilMoisture < 0.16) {
    irrigationType = 'NONE';
  } else if (osm?.nearestWaterway === 'river' && (osm.waterwayDistKm ?? 99) <= 2.5) {
    irrigationType = 'OPEN_WELL';
    source = 'OpenStreetMap river/alluvial proximity + Open-Meteo 5y moisture';
  }

  const available = irrigationType !== 'NONE';
  const moistureScore = clamp((avgSoilMoisture - 0.1) / 0.25, 0.1, 0.95);
  const rainScore = clamp(avgAnnualRainMm / 1100, 0.15, 0.95);
  const waterIndex = clamp(0.55 * moistureScore + 0.45 * rainScore + (irrigationType === 'CANAL' ? 0.1 : 0), 0.05, 0.98);
  const reliability = available ? clamp(waterIndex + 0.08, 0.25, 0.96) : 0;
  const fraction = available ? clamp(0.5 + waterIndex * 0.45, 0.3, 0.98) : 0;

  return {
    irrigationAvailable: available,
    irrigationType,
    irrigationReliability: round(reliability, 2),
    irrigatedAreaFraction: round(fraction, 2),
    waterAvailabilityIndex: round(waterIndex, 2),
    irrigationSource: source,
  };
}

/**
 * Fetches 5-year online climate, vegetation, irrigation, and road/market data for the
 * selected parcel centroid and converts it into Kshetrapal IndicatorFormState fields.
 */
export async function fetchOnline5YearIndicators(
  lat: number,
  lon: number,
  options: { financedCrop?: '' | FinancedCrop; signal: AbortSignal },
): Promise<OnlineIndicatorResult> {
  const sources: string[] = [];
  const warnings: string[] = [];

  const [daily, modisNdvi, osm] = await Promise.all([
    fetchOpenMeteo5Year(lat, lon, options.signal).catch(() => null),
    fetchOrnlModisNdvi(lat, lon, options.signal).catch(() => null),
    fetchOsmContext(lat, lon, options.signal).catch(() => null),
  ]);

  if (!daily) {
    throw new Error('Could not reach Open-Meteo 5-year climate archive. You can still enter indicators manually.');
  }
  sources.push('Open-Meteo ERA5 5-year archive (2019–2023)');
  if (modisNdvi) sources.push('NASA ORNL MODIS MOD13Q1 NDVI (250m)');
  else warnings.push('MODIS satellite endpoint timed out; seasonal NDVI estimated from Open-Meteo 5-year soil moisture & ET0.');
  const marketRoad = deriveMarketRoadFromContext(osm);
  if (osm) {
    sources.push('OpenStreetMap Overpass (roads, markets, waterways)');
    if (marketRoad.estimated) {
      warnings.push('OpenStreetMap Overpass had partial road/market coverage; missing Market & Road fields were estimated — please review.');
    }
  } else {
    warnings.push('OpenStreetMap Overpass did not return nearby roads/markets; estimated Market & Road defaults applied — please review.');
  }

  // 5-year climatological normals at (lat, lon)
  const baselineByType: Record<'KHARIF' | 'RABI', SeasonClimateStats[]> = { KHARIF: [], RABI: [] };
  for (const w of BASELINE_WINDOWS) {
    const heatThresh = w.seasonType === 'KHARIF' ? 38 : 35;
    baselineByType[w.seasonType].push(computeWindowStats(daily, w.start, w.end, heatThresh));
  }
  const avgStats = (arr: SeasonClimateStats[]) => ({
    rain: arr.reduce((a, b) => a + b.rainSum, 0) / Math.max(1, arr.length),
    tmax: arr.reduce((a, b) => a + b.tmaxMean, 0) / Math.max(1, arr.length),
  });
  const kharifNormal = avgStats(baselineByType.KHARIF);
  const rabiNormal = avgStats(baselineByType.RABI);

  const empty = createEmptyIndicators('REAL_SUPPLIED');
  const weather: SeasonWeatherForm[] = [];
  const vegetation: SeasonVegetationForm[] = [];

  let rabiNdviAcc = 0;
  let rabiCount = 0;
  let totalSoil = 0;

  for (const w of HISTORY_WINDOWS) {
    const heatThresh = w.seasonType === 'KHARIF' ? 38 : 35;
    const stats = computeWindowStats(daily, w.start, w.end, heatThresh);
    const norm = w.seasonType === 'KHARIF' ? kharifNormal : rabiNormal;
    const normalRain = Math.max(10, norm.rain);
    const tmaxAnom = clamp(stats.tmaxMean - norm.tmax, -15, 15);
    const precipDeficit = 1 - stats.rainSum / normalRain;
    const aridity = stats.et0Sum / Math.max(10, stats.rainSum);
    const droughtIdx = clamp(precipDeficit * 4.5 + clamp((aridity - 1.2) * 0.9, 0, 5.5), 0.1, 10);

    weather.push({
      seasonId: w.seasonId,
      rainfallMm: round(clamp(stats.rainSum, 0, 10000), 1),
      rainfallNormalMm: round(clamp(normalRain, 1, 10000), 1),
      tmaxMeanC: round(clamp(stats.tmaxMean, -10, 55), 1),
      tmaxAnomalyC: round(tmaxAnom, 2),
      heatStressDays: String(clamp(Math.round(stats.heatStressDays), 0, 183)),
      droughtIndex: round(droughtIdx, 2),
    });

    const ndvi = modisNdvi?.get(w.seasonId) ?? estimateSeasonalNdviFromClimate(stats, normalRain, w.seasonType);
    if (w.seasonType === 'RABI') {
      rabiNdviAcc += ndvi.mean;
      rabiCount += 1;
    }
    totalSoil += stats.soilMean;

    vegetation.push({
      seasonId: w.seasonId,
      ndviMean: round(ndvi.mean, 3),
      ndviMin: round(ndvi.min, 3),
      ndviMax: round(ndvi.max, 3),
      ndviStd: round(ndvi.std, 3),
      cropType: inferCropType(w.seasonType, stats.rainSum, ndvi.max, options.financedCrop),
    });
  }

  const avgAnnualRain = kharifNormal.rain + rabiNormal.rain;
  const avgSoil = totalSoil / HISTORY_WINDOWS.length;
  const rabiNdviMean = rabiCount > 0 ? rabiNdviAcc / rabiCount : 0.35;
  const irr = deriveIrrigationFromContext(avgSoil, avgAnnualRain, rabiNdviMean, osm);

  const patch: Partial<IndicatorFormState> = {
    observationDate: '2023-11-15',
    dataSource: modisNdvi
      ? 'online_5y_open_meteo_modis_osm'
      : 'online_5y_open_meteo_osm',
    vegetation,
    weather,
    ...irr,
    distanceToMarketKm: marketRoad.distanceToMarketKm,
    distanceToPavedRoadKm: marketRoad.distanceToPavedRoadKm,
    roadType: marketRoad.roadType,
    distanceToMarketMethod: marketRoad.distanceToMarketMethod,
  };

  return {
    patch: { ...empty, ...patch },
    summary: {
      sources,
      warnings,
      fetchedAt: new Date().toISOString(),
    },
  };
}
