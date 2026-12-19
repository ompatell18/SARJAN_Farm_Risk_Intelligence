import { afterEach, describe, expect, it, vi } from 'vitest';
import { validateIndicators, toAgriculturalIndicators } from './indicators';
import { fetchOnline5YearIndicators } from './onlineIndicators';

function buildOpenMeteoDaily() {
  const time: string[] = [];
  const precipitation_sum: number[] = [];
  const temperature_2m_max: number[] = [];
  const et0_fao_evapotranspiration: number[] = [];
  const soil_moisture_0_to_7cm_mean: number[] = [];

  const start = new Date('2019-06-01T00:00:00Z');
  const end = new Date('2023-11-15T00:00:00Z');
  for (let d = new Date(start); d <= end; d.setUTCDate(d.getUTCDate() + 1)) {
    const iso = d.toISOString().slice(0, 10);
    const month = d.getUTCMonth() + 1;
    const isKharif = month >= 6 && month <= 10;
    time.push(iso);
    precipitation_sum.push(isKharif ? 5.2 : 0.4);
    temperature_2m_max.push(isKharif ? 34.0 : 28.5);
    et0_fao_evapotranspiration.push(isKharif ? 4.8 : 3.5);
    soil_moisture_0_to_7cm_mean.push(isKharif ? 0.31 : 0.21);
  }
  return {
    daily: {
      time,
      precipitation_sum,
      temperature_2m_max,
      et0_fao_evapotranspiration,
      soil_moisture_0_to_7cm_mean,
    },
  };
}

describe('fetchOnline5YearIndicators', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('populates all 4 indicator groups from Open-Meteo, MODIS, and Overpass and passes validation', async () => {
    const omPayload = buildOpenMeteoDaily();
    const modisPayload = {
      scale: '0.0001',
      subset: [
        { calendar_date: '2021-06-26', data: [2800] },
        { calendar_date: '2021-09-14', data: [6400] },
        { calendar_date: '2021-12-03', data: [3100] },
        { calendar_date: '2022-02-18', data: [5800] },
        { calendar_date: '2022-07-12', data: [3500] },
        { calendar_date: '2022-09-30', data: [6700] },
        { calendar_date: '2022-12-19', data: [3300] },
        { calendar_date: '2023-02-18', data: [5600] },
        { calendar_date: '2023-07-12', data: [3200] },
        { calendar_date: '2023-09-30', data: [6500] },
      ],
    };
    const osmPayload = {
      elements: [
        { type: 'way', center: { lat: 21.18, lon: 72.83 }, tags: { highway: 'secondary' } },
        { type: 'way', center: { lat: 21.175, lon: 72.835 }, tags: { waterway: 'canal' } },
        { type: 'node', lat: 21.22, lon: 72.85, tags: { place: 'town' } },
      ],
    };

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('archive-api.open-meteo.com')) {
        return new Response(JSON.stringify(omPayload), { status: 200 });
      }
      if (url.includes('modis.ornl.gov')) {
        return new Response(JSON.stringify(modisPayload), { status: 200 });
      }
      if (url.includes('overpass-api.de')) {
        return new Response(JSON.stringify(osmPayload), { status: 200 });
      }
      return new Response('{}', { status: 404 });
    });

    const controller = new AbortController();
    const result = await fetchOnline5YearIndicators(21.17, 72.83, {
      financedCrop: 'WHEAT',
      signal: controller.signal,
    });

    expect(result.summary.sources).toHaveLength(3);
    expect(result.summary.warnings).toHaveLength(0);

    const state = result.patch as Parameters<typeof validateIndicators>[0];
    const validation = validateIndicators(state);
    expect(Object.keys(validation.errors)).toHaveLength(0);
    expect(validation.availableGroups).toEqual(['vegetation', 'weather_drought', 'irrigation', 'market_access']);
    expect(validation.missingGroups).toHaveLength(0);

    const req = toAgriculturalIndicators(state);
    expect(req?.vegetation?.ndviSeasons).toHaveLength(5);
    expect(req?.weather?.weatherSeasons).toHaveLength(5);
    expect(req?.irrigation?.irrigationType).toBe('CANAL');
    expect(req?.market?.roadType).toBe('PAVED_ALL_WEATHER');
  });

  it('falls back to Open-Meteo agro-climatic NDVI when MODIS fails', async () => {
    const omPayload = buildOpenMeteoDaily();
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('archive-api.open-meteo.com')) {
        return new Response(JSON.stringify(omPayload), { status: 200 });
      }
      return new Response('timeout', { status: 504 });
    });

    const controller = new AbortController();
    const result = await fetchOnline5YearIndicators(21.17, 72.83, { signal: controller.signal });

    expect(result.summary.sources).toEqual(['Open-Meteo ERA5 5-year archive (2019–2023)']);
    expect(result.summary.warnings).toHaveLength(2);
    expect(result.patch.vegetation).toHaveLength(5);
    expect(result.patch.weather).toHaveLength(5);
    expect(result.patch.distanceToMarketKm).toBe('8.5');
    expect(result.patch.distanceToPavedRoadKm).toBe('2.00');
    expect(result.patch.roadType).toBe('GRAVEL');
    expect(result.patch.distanceToMarketMethod).toBe('road_network');

    const validation = validateIndicators(result.patch as Parameters<typeof validateIndicators>[0]);
    expect(Object.keys(validation.errors)).toHaveLength(0);
    expect(validation.availableGroups).toEqual(['vegetation', 'weather_drought', 'irrigation', 'market_access']);
  });

  it('uses Overpass mirror fallback and estimates missing market distance from partial OSM data', async () => {
    const omPayload = buildOpenMeteoDaily();
    const partialOsmPayload = {
      elements: [
        { type: 'way', center: { lat: 21.18, lon: 72.83 }, tags: { highway: 'secondary' } },
      ],
    };

    vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = typeof input === 'string' ? input : input.toString();
      if (url.includes('archive-api.open-meteo.com')) {
        return new Response(JSON.stringify(omPayload), { status: 200 });
      }
      if (url.includes('overpass-api.de')) {
        return new Response('rate limited', { status: 429 });
      }
      if (url.includes('overpass.kumi.systems')) {
        return new Response(JSON.stringify(partialOsmPayload), { status: 200 });
      }
      return new Response('timeout', { status: 504 });
    });

    const controller = new AbortController();
    const result = await fetchOnline5YearIndicators(21.17, 72.83, { signal: controller.signal });

    expect(result.summary.sources).toContain('OpenStreetMap Overpass (roads, markets, waterways)');
    expect(result.summary.warnings.some((w) => w.includes('partial road/market coverage'))).toBe(true);
    expect(result.patch.roadType).toBe('PAVED_ALL_WEATHER');
    expect(Number(result.patch.distanceToPavedRoadKm)).toBeGreaterThan(0);
    expect(Number(result.patch.distanceToMarketKm)).toBeGreaterThan(0);
  });
});
