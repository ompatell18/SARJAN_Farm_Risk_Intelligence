/**
 * Basemap sources. All are free, need no API key and no account (checked 2026-12-18); none is a secret.
 * Licences and limits: docs/10-gis-parcel-management/03_tile_licensing_and_attribution.md.
 * Privacy note (tiles are fetched directly from the user's browser to third-party CDNs):
 * docs/06-security/09_third_party_tile_privacy.md.
 * URLs can be overridden with VITE_MAP_* variables (e.g. to point at a self-hosted tile server).
 */
export type BasemapId = 'street' | 'satellite' | 'terrain' | 'hybrid';

export interface Basemap {
  id: BasemapId;
  label: string;
  source: string;           // short human description of the actual source
  attribution: string;      // shown under the map whenever this mode is active
  note?: string;            // honest limitation shown with the mode
}

const env = import.meta.env as Record<string, string | undefined>;

export const MAP_SOURCES = {
  /** OpenFreeMap "Liberty": vector tiles built from OpenStreetMap data. */
  vectorStyle: env.VITE_MAP_VECTOR_STYLE_URL ?? 'https://tiles.openfreemap.org/styles/liberty',
  glyphs: env.VITE_MAP_GLYPHS_URL ?? 'https://tiles.openfreemap.org/fonts/{fontstack}/{range}.pbf',
  /** EOX Sentinel-2 cloudless 2024 mosaic (10 m). CC BY-NC-SA 4.0: non-commercial use. */
  satelliteTiles: env.VITE_MAP_SATELLITE_TILES ?? 'https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2024_3857/default/g/{z}/{y}/{x}.jpg',
  satelliteMaxZoom: Number(env.VITE_MAP_SATELLITE_MAXZOOM ?? 15),
  /** OpenTopoMap: SRTM elevation, contours and hill shading over OpenStreetMap. CC BY-SA. */
  terrainTiles: (env.VITE_MAP_TERRAIN_TILES ?? 'https://a.tile.opentopomap.org/{z}/{x}/{y}.png,https://b.tile.opentopomap.org/{z}/{x}/{y}.png,https://c.tile.opentopomap.org/{z}/{x}/{y}.png').split(','),
  terrainMaxZoom: 17,
  /**
   * Digital Elevation Model for the 3D view (independent of the basemap).
   * AWS Open Data "Terrarium" tiles (Mapzen Terrain Tiles) — RGB-encoded elevation, no API key, public domain.
   * Used only when the user toggles the 3D view; the DEM layer carries no visible imagery on its own.
   */
  demTiles: env.VITE_MAP_DEM_TILES ?? 'https://s3.amazonaws.com/elevation-tiles-prod/terrarium/{z}/{x}/{y}.png',
  demMaxZoom: 15,
  demAttribution: 'Elevation: AWS Open Data Terrain Tiles (Mapzen), public domain',
} as const;

const OSM = '© OpenStreetMap contributors';
const OFM = 'OpenFreeMap';
const S2 = 'Sentinel-2 cloudless 2024 by EOX IT Services GmbH (contains modified Copernicus Sentinel data 2024), CC BY-NC-SA 4.0';
const OTM = `${OSM}, SRTM | map style © OpenTopoMap (CC BY-SA)`;

export const BASEMAPS: Basemap[] = [
  { id: 'street', label: 'Street', source: 'OpenFreeMap vector tiles (OpenStreetMap data)', attribution: `${OFM} ${OSM}` },
  { id: 'satellite', label: 'Satellite', source: 'Sentinel-2 cloudless 2024 mosaic (EOX), 10 m resolution', attribution: S2,
    note: '10 m satellite imagery: fields are visible, individual small-parcel edges may be blurred at close zoom. Non-commercial licence.' },
  { id: 'terrain', label: 'Terrain', source: 'OpenTopoMap (SRTM elevation, contours, hill shading)', attribution: OTM },
  { id: 'hybrid', label: 'Hybrid', source: 'Sentinel-2 cloudless imagery with OpenFreeMap roads and place labels', attribution: `${S2} | ${OFM} ${OSM}`,
    note: '10 m satellite imagery with OpenStreetMap roads and labels.' },
];

export const basemap = (id: BasemapId): Basemap => BASEMAPS.find((b) => b.id === id)!;
