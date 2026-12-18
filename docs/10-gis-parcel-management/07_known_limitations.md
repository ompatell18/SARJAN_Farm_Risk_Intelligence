# 07 · Known limitations

1. **Satellite resolution is 10 m.** Sentinel-2 shows fields, roads and canals, not precise small-parcel edges.
   Beyond zoom 15 the image is only enlarged. Survey-grade imagery would need a licensed (paid) provider, which was
   out of scope.
2. **Satellite licence is non-commercial** (CC BY-NC-SA 4.0). Before commercial use, switch to EOX s2cloudless
   2016 (CC BY 4.0), buy a licence, or self-host a mosaic. See [03](03_tile_licensing_and_attribution.md).
3. **Public tile servers.** OpenFreeMap and OpenTopoMap are free community services without an SLA, and
   OpenTopoMap has a fair-use policy. The app degrades gracefully: it shows a banner and keeps the form working. For production, self-host
   (OpenFreeMap publishes its stack; PMTiles are an option) and set `VITE_MAP_*`.
4. **Internet required for basemaps.** Offline, the parcel still draws on a plain background and WKT entry and
   registration work, but no basemap is shown.
5. **Browser checks are a preview.** Self-intersection checking is skipped above 2,000 vertices, and holes-in-shell
   and overlapping parts are left to the API. The API remains authoritative and its messages are shown.
6. **No editing of stored parcels.** There is no update endpoint, by design. A corrected boundary has to be
   registered under a new ID. Adding an update or versioning flow would need a new endpoint with audit, and it
   was not added.
7. **No parcel list or map search.** Lookup is by exact parcel ID (no list endpoint exists). There is no
   place-name geocoder, since that would add a third-party service.
8. **No snapping or measurement tools** (edge lengths, snapping to neighbouring parcels).
9. **Requires WebGL.** Without it the map area explains this and the WKT workflow still works.
10. **Bundle size.** MapLibre adds about 308 kB gzip plus its worker, loaded only on parcel pages. The main bundle
    is unchanged.
11. **Production bundle not exercised in a browser.** It builds and emits the worker, but live testing used the
    dev server because Keycloak only allows the `localhost:5173` origin.
12. **Touch editing** (drag via touch events) is implemented but was only tested with mouse input and jsdom
    events, not on a physical tablet.
