package com.kshetrapal.coreapi.security;

import com.kshetrapal.coreapi.audit.AuditOutcome;
import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.entity.AuditEventType;
import jakarta.servlet.http.HttpServletRequest;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Component;
import org.springframework.web.servlet.HandlerMapping;

/**
 * Audits a 403 for an authenticated user (who tried what). Unauthenticated 401s are only logged: they carry no
 * verified identity and auditing them would let anyone fill the audit table.
 */
@Component
public class AccessDeniedRecorder {

    private static final Logger log = LoggerFactory.getLogger(AccessDeniedRecorder.class);
    private final AuditService audit;

    public AccessDeniedRecorder(AuditService audit) {
        this.audit = audit;
    }

    public void record(HttpServletRequest request, String reason) {
        String target = target(request);
        log.info("access denied target=\"{}\" reason={}", target, reason);
        if (!(SecurityContextHolder.getContext().getAuthentication() instanceof JwtAuthenticationToken)) {
            return;
        }
        try {
            audit.recordStandalone(AuditEventType.ACCESS_DENIED, "ENDPOINT", target, AuditOutcome.DENIED,
                    Map.of("reason", reason));
        } catch (RuntimeException e) {   // a failing audit write must not turn a 403 into a 500
            log.error("could not record ACCESS_DENIED audit event: {}", e.getClass().getSimpleName());
        }
    }

    private static final java.util.Set<String> ROUTE_WORDS = java.util.Set.of(
            "api", "v1", "parcels", "assessments", "decision", "decisions", "audit-events", "model-info", "me");

    /**
     * "METHOD /route/{template}". When the handler is not resolved yet (URL-rule denial), path segments that
     * are not route words become "{id}", so parcel or assessment ids never reach logs or audit (max 64 chars).
     */
    static String target(HttpServletRequest request) {
        Object pattern = request.getAttribute(HandlerMapping.BEST_MATCHING_PATTERN_ATTRIBUTE);
        String path = pattern != null ? pattern.toString() : normalize(request.getRequestURI());
        String t = request.getMethod() + " " + path;
        return t.length() <= 64 ? t : t.substring(0, 64);
    }

    static String normalize(String uri) {
        if (uri == null || uri.isEmpty()) {
            return "/";
        }
        StringBuilder sb = new StringBuilder();
        for (String seg : uri.split("/")) {
            if (seg.isEmpty()) {
                continue;
            }
            sb.append('/').append(ROUTE_WORDS.contains(seg) ? seg : "{id}");
        }
        return sb.isEmpty() ? "/" : sb.toString();
    }
}
