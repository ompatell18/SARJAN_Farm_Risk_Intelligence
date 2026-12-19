package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.entity.AssessmentStatus;
import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * Optional filters for listing assessments; null (or an empty list) means "any". {@code to} is exclusive.
 * {@code statuses} matches any of the given statuses; {@code hasDecision} selects assessments with
 * ({@code true}) or without ({@code false}) a recorded officer decision.
 */
public record AssessmentFilter(String parcelId, List<AssessmentStatus> statuses, String riskBand, String modelVersion,
                               UUID applicationId, Instant from, Instant to, Boolean hasDecision) {

    public AssessmentFilter {
        statuses = statuses == null ? List.of() : List.copyOf(statuses);
    }
}
