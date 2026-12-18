import '@testing-library/jest-dom/vitest';
import { cleanup } from '@testing-library/react';
import { http, HttpResponse } from 'msw';
import { afterAll, afterEach, beforeAll, beforeEach, vi } from 'vitest';
import { MAP_SOURCES } from '../components/map/basemaps';
import { FAKE_VECTOR_STYLE, FakeMap } from './fakeMaplibre';
import { server } from './server';

// jsdom has no WebGL: every test gets the recording fake instead of maplibre-gl
vi.mock('../components/map/mapEngine', async () => (await import('./fakeMaplibre')).fakeMaplibreModule);

const vectorStyle = http.get(MAP_SOURCES.vectorStyle, () => HttpResponse.json(FAKE_VECTOR_STYLE));

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }));
beforeEach(() => { FakeMap.reset(); server.use(vectorStyle); });
afterEach(() => { server.resetHandlers(); cleanup(); });
afterAll(() => server.close());
