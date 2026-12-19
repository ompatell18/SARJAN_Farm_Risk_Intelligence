package com.kshetrapal.coreapi.config;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.Positive;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Parcel geometry plausibility limits ({@code kshetrapal.geometry.*}). The area defaults equal the Python
 * engine's {@code PARCEL_MIN_AREA_HA} / {@code PARCEL_MAX_AREA_HA}, so a parcel the backend accepts is
 * not later rejected by the engine for its size.
 */
@Validated
@ConfigurationProperties("kshetrapal.geometry")
public record GeometryProperties(
        @Positive double minAreaHa,
        @Positive double maxAreaHa,
        @Min(4) int maxVertices,
        @Min(100) int maxWktLength) {
}
