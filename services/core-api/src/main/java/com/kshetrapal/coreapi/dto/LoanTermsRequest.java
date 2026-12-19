package com.kshetrapal.coreapi.dto;

import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.Digits;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Positive;
import java.math.BigDecimal;

/**
 * Proposed loan terms. Give {@code loanAmountInr} plus {@code loanToSofRatio} and/or
 * {@code scaleOfFinanceInrHa}. Which seasons the model supports is decided by the engine (currently only
 * RABI_2023_24); the backend checks the format and passes the engine's verdict through.
 */
public record LoanTermsRequest(
        @NotNull @Positive @DecimalMax("1000000000") @Digits(integer = 12, fraction = 2)
        BigDecimal loanAmountInr,

        @Positive @DecimalMax("5") @Digits(integer = 1, fraction = 4)
        BigDecimal loanToSofRatio,

        @Positive @DecimalMax("1000000") @Digits(integer = 7, fraction = 2)
        BigDecimal scaleOfFinanceInrHa,

        @Pattern(regexp = Patterns.FINANCED_CROP, message = "must be a supported financed crop (not FALLOW)")
        String financedCrop,

        @Pattern(regexp = Patterns.SEASON, message = "must look like KHARIF_2024 or RABI_2023_24")
        String financedSeason) {

    public static final String DEFAULT_SEASON = "RABI_2023_24";

    @AssertTrue(message = "loanTerms needs loanToSofRatio or scaleOfFinanceInrHa")
    public boolean isRatioOrScaleOfFinancePresent() {
        return loanToSofRatio != null || scaleOfFinanceInrHa != null;
    }

    public String seasonOrDefault() {
        return financedSeason == null ? DEFAULT_SEASON : financedSeason;
    }
}
