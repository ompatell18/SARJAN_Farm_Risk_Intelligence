package com.kshetrapal.coreapi.dto;

import java.time.Instant;
import java.util.UUID;
import tools.jackson.databind.JsonNode;

/**
 * A stored assessment.
 *
 * <p>{@code risk} is null unless {@code status} is COMPLETED: the backend never creates a score the
 * engine withheld. {@code result} is the engine's assessment (indicators, prediction, SHAP contributors,
 * reason codes, provenance, missing / imputed values, warnings, disclaimers) with only engine-internal
 * bookkeeping fields removed; the database keeps the response completely unmodified.
 */
public record AssessmentResponse(
        UUID assessmentId,
        UUID applicationId,
        String parcelId,
        String status,
        String errorCode,
        RiskSummary risk,
        Boolean usesSyntheticData,
        boolean decisionSupportOnly,
        String notice,
        JsonNode disclaimers,
        DecisionResponse officerDecision,
        Instant createdAt,
        JsonNode result) {

    public static final String NOTICE = "Decision-support information only. Kshetrapal does not approve or reject "
            + "loans; any decision is made and recorded by a credit officer.";
}
