package com.kshetrapal.coreapi.dto;

import java.time.Instant;
import java.util.List;
import java.util.UUID;
import tools.jackson.databind.JsonNode;

/**
 * One audit record (ADMIN only). {@code actorVerified=false} with {@code actorId="unauthenticated"} marks
 * events recorded before authentication existed (Phase 6); they are shown exactly as stored.
 */
public record AuditEventResponse(
        UUID eventId,
        String eventType,
        String entityType,
        String entityId,
        String actorId,
        boolean actorVerified,
        List<String> actorRoles,
        String outcome,
        String requestId,
        JsonNode details,
        Instant occurredAt) {
}
