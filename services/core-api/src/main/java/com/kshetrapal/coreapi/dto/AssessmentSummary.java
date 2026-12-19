package com.kshetrapal.coreapi.dto;

import java.time.Instant;
import java.util.UUID;

/** List item for {@code GET /api/v1/assessments}; fetch the assessment for the full engine result. */
public record AssessmentSummary(
        UUID assessmentId,
        UUID applicationId,
        String parcelId,
        String status,
        String errorCode,
        RiskSummary risk,
        Boolean usesSyntheticData,
        boolean hasOfficerDecision,
        Instant createdAt) {
}
