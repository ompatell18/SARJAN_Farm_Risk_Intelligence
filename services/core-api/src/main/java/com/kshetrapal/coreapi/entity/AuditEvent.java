package com.kshetrapal.coreapi.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.annotations.ColumnTransformer;
import org.hibernate.annotations.Immutable;

/** Append-only record of an important business action (a database trigger blocks UPDATE and DELETE). */
@Entity
@Immutable
@Table(name = "audit_events")
public class AuditEvent {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "event_id", nullable = false, unique = true)
    private UUID eventId;

    @Enumerated(EnumType.STRING)
    @Column(name = "event_type", nullable = false, length = 64)
    private AuditEventType eventType;

    @Column(name = "entity_type", nullable = false, length = 32)
    private String entityType;

    @Column(name = "entity_id", nullable = false, length = 64)
    private String entityId;

    @Column(name = "actor_id", nullable = false, length = 128)
    private String actorId;

    @Column(name = "actor_verified", nullable = false)
    private boolean actorVerified;

    @Column(name = "actor_roles", length = 200)
    private String actorRoles;

    @Column(name = "outcome", length = 16)
    private String outcome;

    @Column(name = "request_id", length = 64)
    private String requestId;

    @ColumnTransformer(write = "?::jsonb")
    @Column(name = "details", nullable = false, columnDefinition = "jsonb")
    private String details;

    @Column(name = "occurred_at", nullable = false)
    private Instant occurredAt;

    protected AuditEvent() {
    }

    public AuditEvent(AuditEventType eventType, String entityType, String entityId, String actorId,
                      boolean actorVerified, String actorRoles, String outcome, String requestId, String details) {
        this.eventId = UUID.randomUUID();
        this.eventType = eventType;
        this.entityType = entityType;
        this.entityId = entityId;
        this.actorId = actorId;
        this.actorVerified = actorVerified;
        this.actorRoles = actorRoles;
        this.outcome = outcome;
        this.requestId = requestId;
        this.details = details;
    }

    @PrePersist
    void onCreate() {
        occurredAt = Instant.now();
    }

    public UUID getEventId() { return eventId; }
    public AuditEventType getEventType() { return eventType; }
    public String getEntityType() { return entityType; }
    public String getEntityId() { return entityId; }
    public String getActorId() { return actorId; }
    public boolean isActorVerified() { return actorVerified; }
    public String getActorRoles() { return actorRoles; }
    public String getOutcome() { return outcome; }
    public String getRequestId() { return requestId; }
    public String getDetails() { return details; }
    public Instant getOccurredAt() { return occurredAt; }
}
