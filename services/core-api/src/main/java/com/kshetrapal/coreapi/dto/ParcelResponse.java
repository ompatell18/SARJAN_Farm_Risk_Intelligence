package com.kshetrapal.coreapi.dto;

import java.math.BigDecimal;
import java.time.Instant;

/** A registered parcel. Coordinates are EPSG:4326 (longitude, latitude). */
public record ParcelResponse(
        String parcelId,
        String crs,
        String boundaryWkt,
        Centroid centroid,
        BigDecimal geodesicAreaHa,
        BigDecimal recordedAreaHa,
        Location location,
        String soilType,
        Instant createdAt,
        Instant updatedAt) {

    public record Centroid(double lon, double lat) {
    }

    public record Location(String stateName, String districtName, String villageName) {
    }
}
