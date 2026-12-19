package com.kshetrapal.coreapi.dto;

import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;

/**
 * Registers a parcel. {@code boundaryWkt} is a POLYGON or MULTIPOLYGON in EPSG:4326, longitude latitude order.
 */
public record RegisterParcelRequest(
        @NotBlank @Size(max = 64) @Pattern(regexp = Patterns.PARCEL_ID, message = "may contain only letters, digits and . _ : -")
        String parcelId,

        @NotBlank @Size(max = 200_000)
        String boundaryWkt,

        @Positive @DecimalMax("10000") @Digits(integer = 8, fraction = 4)
        BigDecimal recordedAreaHa,

        @Size(max = 100) @Pattern(regexp = Patterns.PLACE_NAME, message = "contains unsupported characters")
        String stateName,

        @Size(max = 100) @Pattern(regexp = Patterns.PLACE_NAME, message = "contains unsupported characters")
        String districtName,

        @Size(max = 100) @Pattern(regexp = Patterns.PLACE_NAME, message = "contains unsupported characters")
        String villageName,

        @Pattern(regexp = Patterns.SOIL_TYPE, message = "must be ALLUVIAL, BLACK_COTTON, RED_LATERITE or ARID_SANDY")
        String soilType) {
}
