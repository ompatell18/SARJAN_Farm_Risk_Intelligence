package com.kshetrapal.coreapi.dto;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.util.Map;

/**
 * Request DTOs for the four Tier-1 narrative endpoints.
 *
 * <p>The {@code assessment} field is accepted as an open {@code Map} rather than typed to
 * {@code AssessmentResponse}: the engine payload shape evolves with the engine and typing it twice
 * would force this module to track every additive change. Field-level validation lives in Jakarta
 * Validation annotations; the engine applies its own schema on the Python side.
 */
public final class NarrativeRequests {

    private NarrativeRequests() {
    }

    public record BriefRequest(
            @NotNull Map<String, Object> assessment) {
    }

    public record DraftCommentRequest(
            @NotNull Map<String, Object> assessment,
            @NotBlank @Pattern(regexp = "^(APPROVE|REJECT|REFER_FOR_REVIEW|REQUEST_MORE_INFORMATION)$") String decision,
            @Size(max = 2000) String officerNote) {
    }

    public record OverrideCoachRequest(
            @NotNull Map<String, Object> assessment,
            @NotBlank @Pattern(regexp = "^(APPROVE|REJECT|REFER_FOR_REVIEW|REQUEST_MORE_INFORMATION)$") String decision,
            @Size(max = 2000) String officerReason) {
    }

    public record FarmerLetterRequest(
            @NotNull Map<String, Object> assessment,
            @NotBlank @Pattern(regexp = "^(en|hi|gu|mr)$") String language) {
    }

    public record ReportRequest(
            @NotNull Map<String, Object> assessment,
            @NotNull Map<String, Object> decision,
            @NotBlank @Pattern(regexp = "^(officer|farmer|bank)$") String audience,
            @NotBlank @Pattern(regexp = "^(en|hi|gu|mr)$") String language) {
    }
}
