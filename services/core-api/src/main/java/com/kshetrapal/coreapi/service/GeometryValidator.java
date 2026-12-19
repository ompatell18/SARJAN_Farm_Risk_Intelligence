package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.config.GeometryProperties;
import com.kshetrapal.coreapi.exception.ApiException;
import java.util.ArrayList;
import java.util.List;
import org.locationtech.jts.geom.Coordinate;
import org.locationtech.jts.geom.Envelope;
import org.locationtech.jts.geom.Geometry;
import org.locationtech.jts.geom.GeometryFactory;
import org.locationtech.jts.geom.MultiPolygon;
import org.locationtech.jts.geom.Polygon;
import org.locationtech.jts.geom.PrecisionModel;
import org.locationtech.jts.io.ParseException;
import org.locationtech.jts.io.WKTReader;
import org.locationtech.jts.io.WKTWriter;
import org.locationtech.jts.operation.valid.IsValidOp;
import org.locationtech.jts.operation.valid.TopologyValidationError;
import org.springframework.stereotype.Component;

/**
 * Structural validation of a parcel boundary (JTS) before it reaches the database. Invalid geometry is
 * rejected, never repaired. Area plausibility is checked afterwards with PostGIS geodesic measurement.
 *
 * <p>CRS: input is EPSG:4326 with longitude, latitude axis order.
 */
@Component
public class GeometryValidator {

    public static final int SRID = 4326;
    private static final double MAX_SPAN_DEGREES = 1.0;

    private final GeometryProperties props;
    private final GeometryFactory factory = new GeometryFactory(new PrecisionModel(), SRID);

    public GeometryValidator(GeometryProperties props) {
        this.props = props;
    }

    public record ValidGeometry(MultiPolygon geometry, String wkt) {
    }

    public GeometryFactory factory() {
        return factory;
    }

    public ValidGeometry validate(String wkt) {
        if (wkt == null || wkt.isBlank()) {
            throw invalid("Boundary WKT is empty");
        }
        if (wkt.length() > props.maxWktLength()) {
            throw invalid("Boundary WKT exceeds " + props.maxWktLength() + " characters");
        }
        Geometry g;
        try {
            g = new WKTReader(factory).read(wkt);
        } catch (ParseException | IllegalArgumentException e) {
            throw invalid("Malformed WKT: " + firstLine(e.getMessage()));
        }
        if (!(g instanceof Polygon) && !(g instanceof MultiPolygon)) {
            throw invalid("Boundary must be a POLYGON or MULTIPOLYGON, got " + g.getGeometryType().toUpperCase());
        }
        if (g.isEmpty()) {
            throw invalid("Boundary geometry is empty");
        }
        Coordinate[] coords = g.getCoordinates();
        if (coords.length > props.maxVertices()) {
            throw invalid("Boundary has " + coords.length + " vertices (maximum " + props.maxVertices() + ")");
        }
        List<String> errors = new ArrayList<>();
        for (Coordinate c : coords) {
            if (!Double.isNaN(c.getZ())) {
                errors.add("3D coordinates are not supported; send 2D longitude latitude pairs");
                break;
            }
            if (!Double.isFinite(c.x) || !Double.isFinite(c.y)) {
                errors.add("Coordinates must be finite numbers");
                break;
            }
            if (c.x < -180 || c.x > 180 || c.y < -90 || c.y > 90) {
                errors.add("Coordinates out of range for EPSG:4326 (longitude -180..180, latitude -90..90);"
                        + " check the axis order is longitude latitude");
                break;
            }
        }
        if (!errors.isEmpty()) {
            throw invalid(errors.getFirst());
        }
        IsValidOp op = new IsValidOp(g);
        if (!op.isValid()) {
            TopologyValidationError err = op.getValidationError();
            Coordinate at = err.getCoordinate();
            throw invalid("Invalid polygon geometry: " + err.getMessage()
                    + (at == null ? "" : String.format(" near (%.6f %.6f)", at.x, at.y)));
        }
        Envelope env = g.getEnvelopeInternal();
        if (env.getWidth() > MAX_SPAN_DEGREES || env.getHeight() > MAX_SPAN_DEGREES) {
            throw invalid("Boundary spans more than 1 degree; not a plausible farm parcel");
        }
        MultiPolygon mp = g instanceof Polygon p ? factory.createMultiPolygon(new Polygon[]{p}) : (MultiPolygon) g;
        mp.setSRID(SRID);
        return new ValidGeometry(mp, new WKTWriter(2).write(mp));
    }

    /** Area plausibility, using the geodesic area measured by PostGIS. */
    public void checkArea(double geodesicAreaHa) {
        if (!(geodesicAreaHa >= props.minAreaHa()) || geodesicAreaHa > props.maxAreaHa()) {
            throw invalid(String.format("Unrealistic parcel area %.4f ha (allowed %.2f to %.0f ha)",
                    geodesicAreaHa, props.minAreaHa(), props.maxAreaHa()));
        }
    }

    static ApiException invalid(String message) {
        return ApiException.unprocessable("INVALID_GEOMETRY", "Parcel boundary is invalid", List.of(message));
    }

    private static String firstLine(String s) {
        if (s == null) {
            return "unparseable input";
        }
        String line = s.lines().findFirst().orElse(s);
        return line.length() > 200 ? line.substring(0, 200) + "..." : line;
    }
}
