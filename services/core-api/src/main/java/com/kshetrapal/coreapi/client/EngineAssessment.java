package com.kshetrapal.coreapi.client;

import com.kshetrapal.coreapi.entity.AssessmentStatus;
import java.math.BigDecimal;

/**
 * A validated engine assessment. {@code risk} is non-null only for COMPLETED assessments.
 *
 * @param rawJson the complete engine response exactly as received
 */
public record EngineAssessment(
        int httpStatus,
        String engineAssessmentId,
        AssessmentStatus status,
        String errorCode,
        Risk risk,
        Boolean usesSyntheticData,
        String rawJson) {

    public record Risk(BigDecimal probability, short score, String band, String modelVersion) {
    }
}
