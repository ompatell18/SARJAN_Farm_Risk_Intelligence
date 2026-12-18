/**
 * Loads MapLibre GL JS with its web worker bundled by Vite (`?worker&url`), so tile parsing works in the dev
 * server and in production builds alike. Imported lazily by ParcelMap: the ~300 kB (gzip) library is only
 * downloaded on pages that show a map.
 */
import * as maplibre from 'maplibre-gl';
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url';

maplibre.setWorkerUrl(workerUrl);

export default maplibre;
