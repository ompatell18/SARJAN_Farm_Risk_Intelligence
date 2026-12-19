package com.kshetrapal.coreapi.audit;

import com.kshetrapal.coreapi.config.RequestLoggingFilter;
import com.kshetrapal.coreapi.entity.AuditEvent;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.repository.AuditEventRepository;
import java.util.Map;
import org.slf4j.MDC;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Propagation;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.ObjectMapper;

/**
 * Writes append-only audit events: who (authenticated subject and roles), what (event type), on what (entity),
 * when ({@code occurred_at}), with which result ({@code outcome}) and the request id. Callers pass only
 * non-sensitive details (statuses, codes, identifiers); never tokens, passwords, loan amounts or coordinates.
 */
@Service
public class AuditService {

    private final AuditEventRepository repository;
    private final ActorProvider actorProvider;
    private final ObjectMapper mapper;

    public AuditService(AuditEventRepository repository, ActorProvider actorProvider, ObjectMapper mapper) {
        this.repository = repository;
        this.actorProvider = actorProvider;
        this.mapper = mapper;
    }

    /** Joins the caller's transaction, so the event commits or rolls back with the business change. */
    @Transactional(propagation = Propagation.MANDATORY)
    public void record(AuditEventType type, String entityType, String entityId, AuditOutcome outcome,
                       Map<String, ?> details) {
        save(type, entityType, entityId, outcome, details);
    }

    /** Records an event in its own transaction (engine failures, access denials), independent of the caller. */
    @Transactional(propagation = Propagation.REQUIRES_NEW)
    public void recordStandalone(AuditEventType type, String entityType, String entityId, AuditOutcome outcome,
                                 Map<String, ?> details) {
        save(type, entityType, entityId, outcome, details);
    }

    private void save(AuditEventType type, String entityType, String entityId, AuditOutcome outcome,
                      Map<String, ?> details) {
        CurrentActor actor = actorProvider.current();
        repository.save(new AuditEvent(type, entityType, entityId, actor.id(), actor.verified(),
                actor.rolesAsString(), outcome.name(), MDC.get(RequestLoggingFilter.MDC_KEY),
                mapper.writeValueAsString(details)));
    }
}
