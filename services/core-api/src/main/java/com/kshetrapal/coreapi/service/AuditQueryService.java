package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.config.ApiProperties;
import com.kshetrapal.coreapi.dto.AuditEventResponse;
import com.kshetrapal.coreapi.dto.PageResponse;
import com.kshetrapal.coreapi.entity.AuditEvent;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.repository.AuditEventRepository;
import jakarta.persistence.criteria.Predicate;
import java.time.Instant;
import java.util.ArrayList;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import tools.jackson.databind.ObjectMapper;

/** Read-only access to the append-only audit trail (ADMIN). Records are returned exactly as stored. */
@Service
public class AuditQueryService {

    private final AuditEventRepository events;
    private final ApiProperties apiProps;
    private final ObjectMapper mapper;

    public AuditQueryService(AuditEventRepository events, ApiProperties apiProps, ObjectMapper mapper) {
        this.events = events;
        this.apiProps = apiProps;
        this.mapper = mapper;
    }

    @Transactional(readOnly = true)
    public PageResponse<AuditEventResponse> list(AuditEventType eventType, String actorId, String entityType,
                                                 String entityId, String outcome, Instant from, Instant to,
                                                 int page, Integer size) {
        Paging.checkRange(from, to);
        var pageable = Paging.of(apiProps, page, size, Sort.by(Sort.Order.desc("occurredAt"), Sort.Order.desc("id")));
        Specification<AuditEvent> spec = (root, query, cb) -> {
            var p = new ArrayList<Predicate>();
            if (eventType != null) p.add(cb.equal(root.get("eventType"), eventType));
            if (actorId != null) p.add(cb.equal(root.get("actorId"), actorId));
            if (entityType != null) p.add(cb.equal(root.get("entityType"), entityType));
            if (entityId != null) p.add(cb.equal(root.get("entityId"), entityId));
            if (outcome != null) p.add(cb.equal(root.get("outcome"), outcome));
            if (from != null) p.add(cb.greaterThanOrEqualTo(root.get("occurredAt"), from));
            if (to != null) p.add(cb.lessThan(root.get("occurredAt"), to));
            return cb.and(p.toArray(Predicate[]::new));
        };
        Page<AuditEvent> result = events.findAll(spec, pageable);
        return PageResponse.of(result, result.getContent().stream().map(this::toResponse).toList());
    }

    private AuditEventResponse toResponse(AuditEvent e) {
        return new AuditEventResponse(e.getEventId(), e.getEventType().name(), e.getEntityType(), e.getEntityId(),
                e.getActorId(), e.isActorVerified(), AssessmentMapper.splitRoles(e.getActorRoles()), e.getOutcome(),
                e.getRequestId(), mapper.readTree(e.getDetails()), e.getOccurredAt());
    }
}
