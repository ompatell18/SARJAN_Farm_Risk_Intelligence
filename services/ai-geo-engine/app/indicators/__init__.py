"""Phase 4 – geospatial & agricultural indicator engine.

Modules are independent of FastAPI so they can be reused and tested directly:

* ``geometry``    – WKT parsing/validation, CRS transforms, geodesic area, centroid
* ``vegetation``  – NDVI zonal statistics from GeoTIFFs, seasonal NDVI and crop-vigour indicators
* ``weather``     – rainfall, temperature, heat-stress and drought indicators
* ``irrigation``  – irrigation validation and water availability
* ``market``      – centroid-based market / road distances and accessibility indices
* ``providers``   – data sources (synthetic Phase 2 records, local rasters, local vector layers)
* ``engine``      – orchestration, provenance and data-quality summary
* ``model_input`` – conversion to the exact Phase 3 model input schema
"""
