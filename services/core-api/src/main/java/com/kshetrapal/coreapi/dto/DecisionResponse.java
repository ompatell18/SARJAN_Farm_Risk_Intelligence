package com.kshetrapal.coreapi.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;

/**
 * A recorded officer decision. {@code officerId} is the Keycloak subject of the authenticated officer;
 * {@code officerVerified} is false only for decisions recorded before authentication existed (Phase 6).
 */
public record DecisionResponse(
        UUID decisionId,
        UUID assessmentId,
        String decision,
        boolean override,
        String overrideReason,
        String comments,
        String officerId,
        String officerUsername,
        List<String> officerRoles,
        boolean officerVerified,
        Instant decidedAt) {
}
