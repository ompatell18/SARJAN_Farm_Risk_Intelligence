import {
  HISTORY_SEASONS,
  type AgriculturalIndicatorsRequest,
  type CropType,
  type DataMode,
  type HistorySeasonId,
  type IrrigationType,
  type RoadType,
} from '../api/types';

export interface SeasonVegetationForm {
  seasonId: HistorySeasonId;
  ndviMean: string;
  ndviMin: string;
  ndviMax: string;
  ndviStd: string;
  cropType: '' | CropType;
}

export interface SeasonWeatherForm {
  seasonId: HistorySeasonId;
  rainfallMm: string;
  rainfallNormalMm: string;
  tmaxMeanC: string;
  tmaxAnomalyC: string;
  heatStressDays: string;
  droughtIndex: string;
}

export interface IndicatorFormState {
  dataMode: DataMode;
  dataSource: string;
  observationDate: string;
  vegetation: SeasonVegetationForm[];
  weather: SeasonWeatherForm[];
  irrigationAvailable: boolean;
  irrigationType: '' | IrrigationType;
  irrigationReliability: string;
  irrigatedAreaFraction: string;
  waterAvailabilityIndex: string;
  irrigationSource: string;
  distanceToMarketKm: string;
  distanceToPavedRoadKm: string;
  roadType: '' | RoadType;
  distanceToMarketMethod: 'road_network' | 'straight_line';
  marketAvailable: boolean;
}

export function createEmptyIndicators(defaultMode: DataMode = 'AUTO'): IndicatorFormState {
  return {
    dataMode: defaultMode,
    dataSource: 'field_officer_observation',
    observationDate: '',
    vegetation: HISTORY_SEASONS.map((seasonId) => ({
      seasonId,
      ndviMean: '',
      ndviMin: '',
      ndviMax: '',
      ndviStd: '',
      cropType: '',
    })),
    weather: HISTORY_SEASONS.map((seasonId) => ({
      seasonId,
      rainfallMm: '',
      rainfallNormalMm: '',
      tmaxMeanC: '',
      tmaxAnomalyC: '',
      heatStressDays: '',
      droughtIndex: '',
    })),
    irrigationAvailable: false,
    irrigationType: '',
    irrigationReliability: '',
    irrigatedAreaFraction: '',
    waterAvailabilityIndex: '',
    irrigationSource: '',
    distanceToMarketKm: '',
    distanceToPavedRoadKm: '',
    roadType: '',
    distanceToMarketMethod: 'road_network',
    marketAvailable: true,
  };
}

export interface IndicatorValidation {
  errors: Record<string, string>;
  availableGroups: string[];
  missingGroups: string[];
}

function num(v: string): number | undefined {
  const t = v.trim();
  if (!t) return undefined;
  const n = Number(t);
  return Number.isFinite(n) ? n : NaN;
}

export function validateIndicators(state: IndicatorFormState): IndicatorValidation {
  const errors: Record<string, string> = {};
  if (state.dataMode === 'SYNTHETIC_DEMONSTRATION') {
    return {
      errors,
      availableGroups: ['vegetation', 'weather_drought', 'irrigation', 'market_access'],
      missingGroups: [],
    };
  }

  if (state.observationDate.trim() && !/^\d{4}-\d{2}-\d{2}$/.test(state.observationDate.trim())) {
    errors.observationDate = 'Use YYYY-MM-DD format.';
  }

  // Vegetation
  let vegAny = false;
  let vegComplete = true;
  for (const s of state.vegetation) {
    const mean = num(s.ndviMean);
    const min = num(s.ndviMin);
    const max = num(s.ndviMax);
    const std = num(s.ndviStd);
    const hasAny = mean !== undefined || min !== undefined || max !== undefined || std !== undefined || !!s.cropType;
    if (hasAny) vegAny = true;
    if (mean === undefined || min === undefined || max === undefined || std === undefined || !s.cropType) {
      vegComplete = false;
    }
    if (hasAny) {
      for (const [label, val] of [['ndviMean', mean], ['ndviMin', min], ['ndviMax', max]] as const) {
        if (val !== undefined && (Number.isNaN(val) || val < -1 || val > 1)) {
          errors[`veg.${s.seasonId}.${label}`] = 'NDVI must be between -1 and 1.';
        }
      }
      if (min !== undefined && mean !== undefined && max !== undefined && (min > mean || mean > max)) {
        errors[`veg.${s.seasonId}.ndviMean`] = 'Must satisfy ndvi_min <= ndvi_mean <= ndvi_max.';
      }
      if (std !== undefined && (Number.isNaN(std) || std < 0 || std > 1)) {
        errors[`veg.${s.seasonId}.ndviStd`] = 'NDVI std must be between 0 and 1.';
      }
    }
  }

  // Weather
  let weatherAny = false;
  let weatherComplete = true;
  for (const w of state.weather) {
    const rain = num(w.rainfallMm);
    const norm = num(w.rainfallNormalMm);
    const tmax = num(w.tmaxMeanC);
    const anom = num(w.tmaxAnomalyC);
    const heat = num(w.heatStressDays);
    const drought = num(w.droughtIndex);
    const hasAny = [rain, norm, tmax, anom, heat, drought].some((x) => x !== undefined);
    if (hasAny) weatherAny = true;
    if ([rain, norm, tmax, anom, heat, drought].some((x) => x === undefined)) {
      weatherComplete = false;
    }
    if (rain !== undefined && (Number.isNaN(rain) || rain < 0 || rain > 10000)) {
      errors[`weather.${w.seasonId}.rainfallMm`] = 'Rainfall must be 0–10,000 mm.';
    }
    if (norm !== undefined && (Number.isNaN(norm) || norm <= 0 || norm > 10000)) {
      errors[`weather.${w.seasonId}.rainfallNormalMm`] = 'Normal rainfall must be > 0 and <= 10,000 mm.';
    }
    if (tmax !== undefined && (Number.isNaN(tmax) || tmax < -10 || tmax > 55)) {
      errors[`weather.${w.seasonId}.tmaxMeanC`] = 'Tmax must be between -10 and 55 °C.';
    }
    if (anom !== undefined && (Number.isNaN(anom) || anom < -15 || anom > 15)) {
      errors[`weather.${w.seasonId}.tmaxAnomalyC`] = 'Anomaly must be between -15 and 15 °C.';
    }
    if (heat !== undefined && (Number.isNaN(heat) || heat < 0 || heat > 183)) {
      errors[`weather.${w.seasonId}.heatStressDays`] = 'Heat stress days must be 0–183.';
    }
    if (drought !== undefined && (Number.isNaN(drought) || drought < 0 || drought > 10)) {
      errors[`weather.${w.seasonId}.droughtIndex`] = 'Drought index must be 0–10.';
    }
  }

  // Irrigation
  const rel = num(state.irrigationReliability);
  const frac = num(state.irrigatedAreaFraction);
  const wai = num(state.waterAvailabilityIndex);
  const irrAny = !!state.irrigationType || rel !== undefined || frac !== undefined || wai !== undefined;
  const irrComplete = !!state.irrigationType && rel !== undefined && frac !== undefined;
  if (irrAny) {
    if (!state.irrigationType) errors.irrigationType = 'Select an irrigation type.';
    if (state.irrigationType === 'NONE' && state.irrigationAvailable) {
      errors.irrigationType = 'Uncheck irrigation available when type is NONE.';
    }
    if (state.irrigationType && state.irrigationType !== 'NONE' && !state.irrigationAvailable) {
      errors.irrigationType = 'Check irrigation available when type is not NONE.';
    }
    if (rel === undefined || Number.isNaN(rel) || rel < 0 || rel > 1) {
      errors.irrigationReliability = 'Reliability must be between 0 and 1.';
    }
    if (frac === undefined || Number.isNaN(frac) || frac < 0 || frac > 1) {
      errors.irrigatedAreaFraction = 'Irrigated fraction must be between 0 and 1.';
    }
    if (wai !== undefined && (Number.isNaN(wai) || wai < 0 || wai > 1)) {
      errors.waterAvailabilityIndex = 'Water availability index must be between 0 and 1.';
    }
  }

  // Market
  const mDist = num(state.distanceToMarketKm);
  const rDist = num(state.distanceToPavedRoadKm);
  const mktAny = mDist !== undefined || rDist !== undefined || !!state.roadType;
  const mktComplete = mDist !== undefined && rDist !== undefined && !!state.roadType;
  if (mktAny) {
    if (mDist === undefined || Number.isNaN(mDist) || mDist < 0 || mDist > 500) {
      errors.distanceToMarketKm = 'Market distance must be 0–500 km.';
    }
    if (rDist === undefined || Number.isNaN(rDist) || rDist < 0 || rDist > 200) {
      errors.distanceToPavedRoadKm = 'Paved road distance must be 0–200 km.';
    }
    if (!state.roadType) {
      errors.roadType = 'Select a road surface type.';
    }
  }

  const availableGroups: string[] = [];
  const missingGroups: string[] = [];
  (vegAny && vegComplete ? availableGroups : missingGroups).push('vegetation');
  (weatherAny && weatherComplete ? availableGroups : missingGroups).push('weather_drought');
  (irrAny && irrComplete ? availableGroups : missingGroups).push('irrigation');
  (mktAny && mktComplete ? availableGroups : missingGroups).push('market_access');

  return { errors, availableGroups, missingGroups };
}

export function toAgriculturalIndicators(state: IndicatorFormState): AgriculturalIndicatorsRequest | undefined {
  if (state.dataMode === 'SYNTHETIC_DEMONSTRATION') {
    return undefined;
  }
  const obsDate = state.observationDate.trim() || undefined;
  const src = state.dataSource.trim() || undefined;

  const vegSeasons = state.vegetation.filter(
    (s) => num(s.ndviMean) !== undefined && num(s.ndviMin) !== undefined && num(s.ndviMax) !== undefined,
  );
  const cropSeasons = state.vegetation.filter((s) => !!s.cropType);

  const weatherSeasons = state.weather.filter(
    (w) =>
      num(w.rainfallMm) !== undefined ||
      num(w.tmaxMeanC) !== undefined ||
      num(w.droughtIndex) !== undefined,
  );

  const hasVeg = vegSeasons.length > 0 || cropSeasons.length > 0;
  const hasWeather = weatherSeasons.length > 0;
  const rel = num(state.irrigationReliability);
  const frac = num(state.irrigatedAreaFraction);
  const hasIrr = !!state.irrigationType && rel !== undefined && frac !== undefined;
  const mDist = num(state.distanceToMarketKm);
  const rDist = num(state.distanceToPavedRoadKm);
  const hasMkt = mDist !== undefined && rDist !== undefined && !!state.roadType;

  if (!hasVeg && !hasWeather && !hasIrr && !hasMkt) {
    return undefined;
  }

  const req: AgriculturalIndicatorsRequest = {
    schemaVersion: '1.0',
    dataSource: src,
    observationTimestamp: obsDate ? `${obsDate}T00:00:00Z` : undefined,
  };

  if (hasVeg) {
    req.vegetation = {
      ndviUnit: 'ndvi_index',
      observationDate: obsDate,
      dataSource: src,
      ndviSeasons: vegSeasons.length > 0
        ? vegSeasons.map((s) => ({
            seasonId: s.seasonId,
            ndviMean: num(s.ndviMean),
            ndviMin: num(s.ndviMin),
            ndviMax: num(s.ndviMax),
            ndviStd: num(s.ndviStd),
            observationDate: obsDate,
            dataSource: src,
          }))
        : undefined,
      cropSeasons: cropSeasons.length > 0
        ? cropSeasons.map((s) => ({
            seasonId: s.seasonId,
            cropType: s.cropType as CropType,
            observationDate: obsDate,
            dataSource: src,
          }))
        : undefined,
    };
  }

  if (hasWeather) {
    req.weather = {
      rainfallUnit: 'mm',
      temperatureUnit: 'celsius',
      observationDate: obsDate,
      dataSource: src,
      weatherSeasons: weatherSeasons.map((w) => ({
        seasonId: w.seasonId,
        rainfallMm: num(w.rainfallMm),
        rainfallNormalMm: num(w.rainfallNormalMm),
        tmaxMeanC: num(w.tmaxMeanC),
        tmaxAnomalyC: num(w.tmaxAnomalyC),
        heatStressDays: num(w.heatStressDays),
        droughtIndex: num(w.droughtIndex),
        rainfallUnit: 'mm',
        temperatureUnit: 'celsius',
        observationDate: obsDate,
        dataSource: src,
      })),
    };
  }

  if (hasIrr) {
    const wai = num(state.waterAvailabilityIndex);
    req.irrigation = {
      irrigationAvailable: state.irrigationAvailable,
      irrigationType: state.irrigationType as IrrigationType,
      irrigationReliability: rel!,
      irrigatedAreaFraction: frac!,
      waterAvailabilityIndex: wai,
      irrigationSource: state.irrigationSource.trim() || undefined,
      observationDate: obsDate,
      dataSource: src,
    };
    if (wai !== undefined) {
      req.droughtWater = {
        waterAvailabilityIndex: wai,
        observationDate: obsDate,
        dataSource: src,
      };
    }
  }

  if (hasMkt) {
    req.market = {
      distanceToMarketKm: mDist,
      distanceToPavedRoadKm: rDist,
      roadType: state.roadType as RoadType,
      distanceToMarketMethod: state.distanceToMarketMethod,
      marketAvailable: state.marketAvailable,
      distanceUnit: 'km',
      observationDate: obsDate,
      dataSource: src,
    };
  }

  return req;
}
