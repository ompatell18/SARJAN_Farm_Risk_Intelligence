package com.sarjan.coreapi.client;

import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;
import java.math.BigDecimal;

/**
 * Body of {@code POST /api/v1/assessment/farm} on the Python engine (Phase 5 {@code FarmAssessmentRequest}).
 * Only fields the backend owns are sent; indicator data always comes from the engine's providers.
 */
@JsonInclude(JsonInclude.Include.NON_NULL)
public record EngineAssessmentRequest(
        @JsonProperty("parcel_id") String parcelId,
        @JsonProperty("boundary_wkt") String boundaryWkt,
        @JsonProperty("crs_epsg") Integer crsEpsg,
        @JsonProperty("declared_area_ha") BigDecimal declaredAreaHa,
        @JsonProperty("soil_type") String soilType,
        @JsonProperty("loan_terms") LoanTerms loanTerms,
        @JsonProperty("store_result") Boolean storeResult) {

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record LoanTerms(
            @JsonProperty("loan_amount_inr") BigDecimal loanAmountInr,
            @JsonProperty("loan_to_sof_ratio") BigDecimal loanToSofRatio,
            @JsonProperty("scale_of_finance_inr_ha") BigDecimal scaleOfFinanceInrHa,
            @JsonProperty("financed_crop") String financedCrop,
            @JsonProperty("financed_season") String financedSeason) {
    }
}
