package com.kshetrapal.coreapi.dto;

import jakarta.validation.Valid;
import jakarta.validation.constraints.AssertTrue;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.UUID;

/**
 * Requests an assessment of a registered parcel. Either {@code loanTerms} (creates a new loan
 * application) or {@code applicationId} (re-assesses an existing application with its stored terms).
 */
public record CreateAssessmentRequest(
        @NotBlank @Size(max = 64) @Pattern(regexp = Patterns.PARCEL_ID, message = "may contain only letters, digits and . _ : -")
        String parcelId,

        UUID applicationId,

        @Valid
        LoanTermsRequest loanTerms,

        @Pattern(regexp = "^(auto|synthetic_demonstration|real_supplied|AUTO|SYNTHETIC_DEMONSTRATION|REAL_SUPPLIED)$",
                message = "dataMode must be auto, synthetic_demonstration, or real_supplied")
        String dataMode,

        @Valid
        AgriculturalIndicatorsRequest agriculturalIndicators) {

    public CreateAssessmentRequest(String parcelId, UUID applicationId, LoanTermsRequest loanTerms) {
        this(parcelId, applicationId, loanTerms, null, null);
    }

    @AssertTrue(message = "provide exactly one of loanTerms (new application) or applicationId (re-assessment)")
    public boolean isExactlyOneOfLoanTermsOrApplication() {
        return (loanTerms == null) != (applicationId == null);
    }
}
