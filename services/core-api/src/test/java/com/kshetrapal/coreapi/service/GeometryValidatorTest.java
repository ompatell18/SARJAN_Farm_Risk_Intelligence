package com.kshetrapal.coreapi.service;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.kshetrapal.coreapi.config.GeometryProperties;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.support.Fixtures;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;

class GeometryValidatorTest {

    private final GeometryValidator validator = new GeometryValidator(new GeometryProperties(0.01, 100, 50, 200_000));

    @Test
    void polygonIsNormalisedToMultiPolygonInEpsg4326() {
        GeometryValidator.ValidGeometry g = validator.validate(Fixtures.VALID_POLYGON);
        assertThat(g.geometry().getGeometryType()).isEqualTo("MultiPolygon");
        assertThat(g.geometry().getSRID()).isEqualTo(4326);
        assertThat(g.wkt()).startsWith("MULTIPOLYGON");
    }

    @Test
    void multiPolygonIsAccepted() {
        String wkt = "MULTIPOLYGON(((75.80 30.90, 75.801 30.90, 75.801 30.901, 75.80 30.90)),"
                + "((75.81 30.90, 75.811 30.90, 75.811 30.901, 75.81 30.90)))";
        assertThat(validator.validate(wkt).geometry().getNumGeometries()).isEqualTo(2);
    }

    @ParameterizedTest(name = "{0}")
    @CsvSource(delimiter = '|', value = {
            "point             | POINT(75.8 30.9)                                                                 | POLYGON or MULTIPOLYGON",
            "line              | LINESTRING(75.8 30.9, 75.9 30.9)                                                  | POLYGON or MULTIPOLYGON",
            "malformed         | POLYGON((75.8 30.9, 75.9                                                          | Malformed WKT",
            "empty             | POLYGON EMPTY                                                                     | empty",
            "self-intersecting | POLYGON((75.80 30.90, 75.801 30.901, 75.801 30.90, 75.80 30.901, 75.80 30.90))   | Self-intersection",
            "swapped axes      | POLYGON((30.90 175.80, 30.901 175.80, 30.901 175.801, 30.90 175.80))             | out of range",
            "3d                | POLYGON Z((75.80 30.90 1, 75.801 30.90 1, 75.801 30.901 1, 75.80 30.90 1))       | 3D",
            "huge              | POLYGON((75 30, 77 30, 77 32, 75 30))                                             | spans more than 1 degree",
            "unclosed          | POLYGON((75.80 30.90, 75.801 30.90, 75.801 30.901, 75.80 30.901))                | Malformed WKT"
    })
    void invalidGeometryIsRejected(String name, String wkt, String expected) {
        assertThatThrownBy(() -> validator.validate(wkt)).isInstanceOfSatisfying(ApiException.class, e -> {
            assertThat(e.code()).isEqualTo("INVALID_GEOMETRY");
            assertThat(e.details()).singleElement().asString().containsIgnoringCase(expected);
        });
    }

    @Test
    void tooManyVerticesIsRejected() {
        StringBuilder sb = new StringBuilder("POLYGON((");
        for (int i = 0; i < 60; i++) {
            double a = 2 * Math.PI * i / 60;
            sb.append(75.8 + 0.001 * Math.cos(a)).append(' ').append(30.9 + 0.001 * Math.sin(a)).append(", ");
        }
        sb.append(75.801).append(' ').append(30.9).append("))");
        assertThatThrownBy(() -> validator.validate(sb.toString())).isInstanceOfSatisfying(ApiException.class,
                e -> assertThat(e.details().getFirst()).contains("vertices"));
    }

    @Test
    void blankAndOverlongWktAreRejected() {
        assertThatThrownBy(() -> validator.validate(" ")).isInstanceOf(ApiException.class);
        GeometryValidator strict = new GeometryValidator(new GeometryProperties(0.01, 100, 50, 100));
        assertThatThrownBy(() -> strict.validate(Fixtures.VALID_POLYGON + " ".repeat(100)))
                .isInstanceOfSatisfying(ApiException.class, e -> assertThat(e.details().getFirst()).contains("exceeds"));
    }

    @Test
    void areaOutsidePlausibleRangeIsRejected() {
        validator.checkArea(1.1);
        assertThatThrownBy(() -> validator.checkArea(0.001)).isInstanceOf(ApiException.class);
        assertThatThrownBy(() -> validator.checkArea(150)).isInstanceOf(ApiException.class);
        assertThatThrownBy(() -> validator.checkArea(Double.NaN)).isInstanceOf(ApiException.class);
    }
}
