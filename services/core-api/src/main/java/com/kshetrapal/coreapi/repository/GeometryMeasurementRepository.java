package com.kshetrapal.coreapi.repository;

import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.stereotype.Repository;

/**
 * PostGIS measurements of a candidate boundary before it is stored. The WKT is always passed as a
 * bind parameter (never concatenated into SQL).
 */
@Repository
public class GeometryMeasurementRepository {

    /** PostGIS view of a geometry: validity, geodesic area (ha) and centroid (lon/lat, EPSG:4326). */
    public record Measurement(boolean valid, String validityReason, double geodesicAreaHa,
                              double centroidLon, double centroidLat) {
    }

    private static final String SQL = """
            SELECT ST_IsValid(g)                       AS valid,
                   ST_IsValidReason(g)                 AS reason,
                   ST_Area(g::geography) / 10000.0     AS area_ha,
                   ST_X(ST_Centroid(g))                AS lon,
                   ST_Y(ST_Centroid(g))                AS lat
              FROM (SELECT ST_GeomFromText(:wkt, 4326) AS g) s
            """;

    private final JdbcClient jdbc;

    public GeometryMeasurementRepository(JdbcClient jdbc) {
        this.jdbc = jdbc;
    }

    public Measurement measure(String wkt) {
        return jdbc.sql(SQL).param("wkt", wkt).query((rs, n) -> new Measurement(
                rs.getBoolean("valid"), rs.getString("reason"), rs.getDouble("area_ha"),
                rs.getDouble("lon"), rs.getDouble("lat"))).single();
    }
}
