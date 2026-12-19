package com.kshetrapal.coreapi.controller;

import com.kshetrapal.coreapi.dto.AuditEventResponse;
import com.kshetrapal.coreapi.dto.PageResponse;
import com.kshetrapal.coreapi.dto.Patterns;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.security.Roles;
import com.kshetrapal.coreapi.service.AuditQueryService;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.time.Instant;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Audit trail (ADMIN only, read-only; there is no endpoint that changes or deletes audit records). */
@RestController
@RequestMapping(path = "/api/v1/audit-events", produces = MediaType.APPLICATION_JSON_VALUE)
public class AuditEventController {

    private final AuditQueryService service;

    public AuditEventController(AuditQueryService service) {
        this.service = service;
    }

    @GetMapping
    @PreAuthorize(Roles.VIEW_AUDIT)
    public PageResponse<AuditEventResponse> list(
            @RequestParam(required = false) AuditEventType eventType,
            @RequestParam(required = false) @Size(max = 128) @Pattern(regexp = Patterns.OFFICER_ID) String actorId,
            @RequestParam(required = false) @Pattern(regexp = "^[A-Z_]{1,32}$") String entityType,
            @RequestParam(required = false) @Size(max = 64) String entityId,
            @RequestParam(required = false) @Pattern(regexp = "^(SUCCESS|FAILURE|DENIED)$") String outcome,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant to,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(required = false) Integer size) {
        return service.list(eventType, actorId, entityType, entityId, outcome, from, to, page, size);
    }
}
