package com.kshetrapal.coreapi.support;

import java.io.IOException;
import java.io.InputStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;

/**
 * Engine response fixtures captured from the real Phase 5 Python engine
 * ({@code src/test/resources/engine-fixtures}). All data in them is synthetic.
 */
public final class Fixtures {

    public static final String COMPLETED = "completed.json";
    public static final String PARTIAL_INSUFFICIENT = "partial_insufficient.json";
    public static final String PARTIAL_INCOMPATIBLE = "partial_incompatible_market.json";
    public static final String FAILED_GEOMETRY = "failed_invalid_geometry.json";
    public static final String FAILED_UNKNOWN_PARCEL = "failed_unknown_parcel.json";
    public static final String FASTAPI_VALIDATION = "fastapi_validation_error.json";

    /** A ~1.1 ha synthetic rectangle in Punjab (EPSG:4326, lon lat). */
    public static final String VALID_POLYGON =
            "POLYGON((75.8000 30.9000, 75.8010 30.9000, 75.8010 30.9010, 75.8000 30.9010, 75.8000 30.9000))";

    private Fixtures() {
    }

    public static String engine(String name) {
        try (InputStream in = Fixtures.class.getResourceAsStream("/engine-fixtures/" + name)) {
            if (in == null) {
                throw new IllegalArgumentException("missing fixture " + name);
            }
            return new String(in.readAllBytes(), StandardCharsets.UTF_8);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
    }
}
