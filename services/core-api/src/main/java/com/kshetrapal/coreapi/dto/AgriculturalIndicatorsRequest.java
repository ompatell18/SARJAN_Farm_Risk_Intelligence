package com.kshetrapal.coreapi.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.math.BigDecimal;
import java.util.List;
import java.util.Map;

/**
 * Validated, versioned agricultural indicator payload (v1.0) forwarded to the Python AI Geo Engine.
 */
public record AgriculturalIndicatorsRequest(
        @Pattern(regexp = "^1\\.0$", message = "schemaVersion must be 1.0")
        String schemaVersion,

        @Size(max = 120)
        String dataSource,

        @Size(max = 40)
        String observationTimestamp,

        @Valid
        VegetationIndicatorsRequest vegetation,

        @Valid
        WeatherIndicatorsRequest weather,

        @Valid
        DroughtWaterIndicatorsRequest droughtWater,

        @Valid
        IrrigationRequest irrigation,

        @Valid
        MarketRequest market) {

    public record VegetationIndicatorsRequest(
            @Size(min = 1, max = 10)
            List<@Valid NdviSeasonRequest> ndviSeasons,

            @Size(min = 1, max = 10)
            List<@Valid CropSeasonRequest> cropSeasons,

            @Pattern(regexp = "^ndvi_index$", message = "ndviUnit must be ndvi_index")
            String ndviUnit,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record NdviSeasonRequest(
            @NotBlank @Pattern(regexp = "^(KHARIF_\\d{4}|RABI_\\d{4}_\\d{2})$")
            String seasonId,

            @DecimalMin("-1.0") @DecimalMax("1.0")
            BigDecimal ndviMean,

            @DecimalMin("-1.0") @DecimalMax("1.0")
            BigDecimal ndviMin,

            @DecimalMin("-1.0") @DecimalMax("1.0")
            BigDecimal ndviMax,

            @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal ndviStd,

            @Min(0) @Max(400)
            Integer validObservations,

            Boolean imputed,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record CropSeasonRequest(
            @NotBlank @Pattern(regexp = "^(KHARIF_\\d{4}|RABI_\\d{4}_\\d{2})$")
            String seasonId,

            @NotBlank @Pattern(regexp = "^(RICE|WHEAT|COTTON|SOYBEAN|MAIZE|GROUNDNUT|PIGEON_PEA|PEARL_MILLET|SORGHUM|MUSTARD|CHICKPEA|FALLOW)$")
            String cropType,

            @DecimalMin("0.0") @DecimalMax("2.0")
            BigDecimal vigourIndex,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record WeatherIndicatorsRequest(
            @Size(min = 1, max = 10)
            List<@Valid WeatherSeasonRequest> weatherSeasons,

            @Pattern(regexp = "^mm$", message = "rainfallUnit must be mm")
            String rainfallUnit,

            @Pattern(regexp = "^celsius$", message = "temperatureUnit must be celsius")
            String temperatureUnit,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record WeatherSeasonRequest(
            @NotBlank @Pattern(regexp = "^(KHARIF_\\d{4}|RABI_\\d{4}_\\d{2})$")
            String seasonId,

            @DecimalMin("0.0") @DecimalMax("10000.0")
            BigDecimal rainfallMm,

            @DecimalMin("0.0001") @DecimalMax("10000.0")
            BigDecimal rainfallNormalMm,

            @DecimalMin("-100.0") @DecimalMax("1000.0")
            BigDecimal rainfallDeviationPct,

            @DecimalMin("-10.0") @DecimalMax("55.0")
            BigDecimal tmaxMeanC,

            @DecimalMin("-15.0") @DecimalMax("15.0")
            BigDecimal tmaxAnomalyC,

            @DecimalMin("0.0") @DecimalMax("183.0")
            BigDecimal heatStressDays,

            @Size(min = 1, max = 200)
            List<BigDecimal> dailyTmaxC,

            @DecimalMin("0.0") @DecimalMax("10.0")
            BigDecimal droughtIndex,

            @Min(0) @Max(4)
            Integer droughtSeverityLevel,

            Boolean rainfallImputed,

            @Pattern(regexp = "^mm$")
            String rainfallUnit,

            @Pattern(regexp = "^celsius$")
            String temperatureUnit,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record DroughtWaterIndicatorsRequest(
            @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal waterAvailabilityIndex,

            Map<String, @DecimalMin("0.0") @DecimalMax("1.0") BigDecimal> seasonalWaterAvailability,
            Map<String, @DecimalMin("0.0") @DecimalMax("1.0") BigDecimal> seasonalWaterStress,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record IrrigationRequest(
            @NotNull
            Boolean irrigationAvailable,

            @NotBlank @Pattern(regexp = "^(CANAL|TUBEWELL|OPEN_WELL|DRIP_SPRINKLER|TANK|NONE)$")
            String irrigationType,

            @NotNull @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal irrigationReliability,

            @NotNull @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal irrigatedAreaFraction,

            @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal waterAvailabilityIndex,

            Map<String, @DecimalMin("0.0") @DecimalMax("1.0") BigDecimal> seasonalWaterAvailability,
            Map<String, @DecimalMin("0.0") @DecimalMax("1.0") BigDecimal> seasonalWaterStress,

            @Size(max = 120)
            String irrigationSource,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }

    public record MarketRequest(
            @DecimalMin("0.0") @DecimalMax("500.0")
            BigDecimal distanceToMarketKm,

            @DecimalMin("0.0") @DecimalMax("200.0")
            BigDecimal distanceToPavedRoadKm,

            @Pattern(regexp = "^(PAVED_ALL_WEATHER|GRAVEL|KUCHCHA)$")
            String roadType,

            @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal roadAccessIndex,

            @DecimalMin("0.0") @DecimalMax("1.0")
            BigDecimal marketAccessIndex,

            @Pattern(regexp = "^(road_network|straight_line)$")
            String distanceToMarketMethod,

            Boolean marketAvailable,

            @Pattern(regexp = "^km$")
            String distanceUnit,

            @Size(max = 40)
            String observationDate,

            @Size(max = 120)
            String dataSource) {
    }
}
