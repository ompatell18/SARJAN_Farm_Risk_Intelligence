package com.kshetrapal.coreapi.client;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

/**
 * Body of {@code POST /api/v1/assessment/farm} on the Python engine (Phase 5 {@code FarmAssessmentRequest}).
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record EngineAssessmentRequest(
        @JsonProperty("parcel_id") String parcelId,
        @JsonProperty("boundary_wkt") String boundaryWkt,
        @JsonProperty("crs_epsg") Integer crsEpsg,
        @JsonProperty("declared_area_ha") BigDecimal declaredAreaHa,
        @JsonProperty("soil_type") String soilType,
        @JsonProperty("loan_terms") LoanTerms loanTerms,
        @JsonProperty("store_result") Boolean storeResult,
        @JsonProperty("data_mode") String dataMode,
        @JsonProperty("agricultural_indicators") EngineAgriculturalIndicators agriculturalIndicators) {

    public EngineAssessmentRequest(
            String parcelId,
            String boundaryWkt,
            Integer crsEpsg,
            BigDecimal declaredAreaHa,
            String soilType,
            LoanTerms loanTerms,
            Boolean storeResult) {
        this(parcelId, boundaryWkt, crsEpsg, declaredAreaHa, soilType, loanTerms, storeResult, null, null);
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record LoanTerms(
            @JsonProperty("loan_amount_inr") BigDecimal loanAmountInr,
            @JsonProperty("loan_to_sof_ratio") BigDecimal loanToSofRatio,
            @JsonProperty("scale_of_finance_inr_ha") BigDecimal scaleOfFinanceInrHa,
            @JsonProperty("financed_crop") String financedCrop,
            @JsonProperty("financed_season") String financedSeason) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record EngineAgriculturalIndicators(
            @JsonProperty("schema_version") String schemaVersion,
            @JsonProperty("data_source") String dataSource,
            @JsonProperty("observation_timestamp") String observationTimestamp,
            @JsonProperty("vegetation") Vegetation vegetation,
            @JsonProperty("weather") Weather weather,
            @JsonProperty("drought_water") DroughtWater droughtWater,
            @JsonProperty("irrigation") Irrigation irrigation,
            @JsonProperty("market") Market market) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Vegetation(
            @JsonProperty("ndvi_seasons") List<NdviSeason> ndviSeasons,
            @JsonProperty("crop_seasons") List<CropSeason> cropSeasons,
            @JsonProperty("ndvi_unit") String ndviUnit,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record NdviSeason(
            @JsonProperty("season_id") String seasonId,
            @JsonProperty("ndvi_mean") BigDecimal ndviMean,
            @JsonProperty("ndvi_min") BigDecimal ndviMin,
            @JsonProperty("ndvi_max") BigDecimal ndviMax,
            @JsonProperty("ndvi_std") BigDecimal ndviStd,
            @JsonProperty("valid_observations") Integer validObservations,
            @JsonProperty("imputed") Boolean imputed,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record CropSeason(
            @JsonProperty("season_id") String seasonId,
            @JsonProperty("crop_type") String cropType,
            @JsonProperty("vigour_index") BigDecimal vigourIndex,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Weather(
            @JsonProperty("weather_seasons") List<WeatherSeason> weatherSeasons,
            @JsonProperty("rainfall_unit") String rainfallUnit,
            @JsonProperty("temperature_unit") String temperatureUnit,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record WeatherSeason(
            @JsonProperty("season_id") String seasonId,
            @JsonProperty("rainfall_mm") BigDecimal rainfallMm,
            @JsonProperty("rainfall_normal_mm") BigDecimal rainfallNormalMm,
            @JsonProperty("rainfall_deviation_pct") BigDecimal rainfallDeviationPct,
            @JsonProperty("tmax_mean_c") BigDecimal tmaxMeanC,
            @JsonProperty("tmax_anomaly_c") BigDecimal tmaxAnomalyC,
            @JsonProperty("heat_stress_days") BigDecimal heatStressDays,
            @JsonProperty("daily_tmax_c") List<BigDecimal> dailyTmaxC,
            @JsonProperty("drought_index") BigDecimal droughtIndex,
            @JsonProperty("drought_severity_level") Integer droughtSeverityLevel,
            @JsonProperty("rainfall_imputed") Boolean rainfallImputed,
            @JsonProperty("rainfall_unit") String rainfallUnit,
            @JsonProperty("temperature_unit") String temperatureUnit,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record DroughtWater(
            @JsonProperty("water_availability_index") BigDecimal waterAvailabilityIndex,
            @JsonProperty("seasonal_water_availability") Map<String, BigDecimal> seasonalWaterAvailability,
            @JsonProperty("seasonal_water_stress") Map<String, BigDecimal> seasonalWaterStress,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Irrigation(
            @JsonProperty("irrigation_available") Boolean irrigationAvailable,
            @JsonProperty("irrigation_type") String irrigationType,
            @JsonProperty("irrigation_reliability") BigDecimal irrigationReliability,
            @JsonProperty("irrigated_area_fraction") BigDecimal irrigatedAreaFraction,
            @JsonProperty("water_availability_index") BigDecimal waterAvailabilityIndex,
            @JsonProperty("seasonal_water_availability") Map<String, BigDecimal> seasonalWaterAvailability,
            @JsonProperty("seasonal_water_stress") Map<String, BigDecimal> seasonalWaterStress,
            @JsonProperty("irrigation_source") String irrigationSource,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record Market(
            @JsonProperty("distance_to_market_km") BigDecimal distanceToMarketKm,
            @JsonProperty("distance_to_paved_road_km") BigDecimal distanceToPavedRoadKm,
            @JsonProperty("road_type") String roadType,
            @JsonProperty("road_access_index") BigDecimal roadAccessIndex,
            @JsonProperty("market_access_index") BigDecimal marketAccessIndex,
            @JsonProperty("distance_to_market_method") String distanceToMarketMethod,
            @JsonProperty("market_available") Boolean marketAvailable,
            @JsonProperty("distance_unit") String distanceUnit,
            @JsonProperty("observation_date") String observationDate,
            @JsonProperty("data_source") String dataSource) {
    }
}
