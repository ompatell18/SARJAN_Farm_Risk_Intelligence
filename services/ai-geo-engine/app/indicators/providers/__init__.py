"""Indicator data providers.

* :class:`~app.indicators.providers.synthetic.SyntheticPhase2Provider` – Kshetrapal Phase 2 synthetic records
  (always labelled synthetic).
* :class:`~app.indicators.providers.raster.RasterNDVIProvider` – local NDVI GeoTIFFs described by a
  ``catalog.json`` (real or synthetic as declared by the catalog).
* :class:`~app.indicators.providers.vector.VectorAccessProvider` – local GeoJSON market points and
  road lines (real or synthetic as declared by the layer metadata).

New sources (e.g. Sentinel-2-derived NDVI rasters, public weather grids) plug in by implementing the
same small interfaces in :mod:`app.indicators.providers.base`; the indicator calculations do not change.
"""
