/// <reference types="vitest/config" />
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vite';

// The dev server must run on http://localhost:5173: that origin is registered in Keycloak (kshetrapal-web
// redirect URI and web origin) and in the Core API's CORS allow-list.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { host: 'localhost', port: 5173, strictPort: true },
  preview: { host: 'localhost', port: 5173, strictPort: true },
  build: { sourcemap: false, chunkSizeWarningLimit: 700 },
  // MapLibre starts its worker as a module worker (see src/components/map/mapEngine.ts)
  worker: { format: 'es' },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
    // user.type into the WKT textarea re-parses on every keystroke; the heavier GIS component test file also
    // dynamically imports the (mocked) map engine. 15s keeps the suite stable under parallel load.
    testTimeout: 30_000,
    // On Windows the ParcelWorkspace user.type on a long WKT string, running in parallel with other
    // jsdom suites that import the map engine, times out before the button stabilises. One worker is slower
    // overall but removes the flakiness and is still under 30s.
    fileParallelism: false,
  },
});
