package com.kshetrapal.coreapi.security;

import com.kshetrapal.coreapi.service.LogSafe;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.IOException;
import java.time.Clock;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.HttpStatus;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.filter.OncePerRequestFilter;

/**
 * Per-user rate limit (Phase 9 hardening). Runs in the security chain after the bearer token is validated and
 * before authorization, so it counts every authenticated request, including ones that end in 403 (each 403 writes
 * an audit row, so unlimited denied calls could flood the audit table). Unauthenticated requests are not counted
 * here: they are rejected with 401 before any work or database write. Over the limit the caller gets
 * {@code 429 RATE_LIMITED} with {@code Retry-After}; nothing else happens (no engine call, no audit row).
 *
 * <p>Fixed one-minute windows per Keycloak subject. Counting is delegated to {@link RateLimitStore}: memory for
 * a single instance, Redis to share counters across replicas (otherwise the limit becomes per-replica). A
 * gateway (Kong) can also take distributed limits off the Core API entirely.
 */
public class UserRateLimitFilter extends OncePerRequestFilter {

    private static final Logger log = LoggerFactory.getLogger(UserRateLimitFilter.class);

    private final RateLimitProperties props;
    private final RateLimitStore store;
    private final SecurityProblemWriter problems;
    private final Clock clock;

    public UserRateLimitFilter(RateLimitProperties props, RateLimitStore store,
                               SecurityProblemWriter problems, Clock clock) {
        this.props = props;
        this.store = store;
        this.problems = problems;
        this.clock = clock;
    }

    @Override
    protected boolean shouldNotFilter(HttpServletRequest request) {
        return !props.enabled() || !request.getRequestURI().startsWith("/api/");
    }

    @Override
    protected void doFilterInternal(HttpServletRequest request, HttpServletResponse response, FilterChain chain)
            throws ServletException, IOException {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (auth == null || !(auth.getPrincipal() instanceof Jwt jwt) || jwt.getSubject() == null) {
            chain.doFilter(request, response);
            return;
        }
        long now = clock.millis();
        long minute = now / 60_000;
        boolean write = isWrite(request.getMethod());
        RateLimitStore.Counts counts = store.increment(jwt.getSubject(), write, minute);
        if (counts.all() > props.requestsPerMinute() || (write && counts.writes() > props.writesPerMinute())) {
            long retryAfter = Math.max(1, 60 - (now / 1000) % 60);
            log.warn("rate limit exceeded actorRef={} kind={}",
                    LogSafe.ref(jwt.getSubject()), write ? "write" : "request");
            response.setHeader("Retry-After", Long.toString(retryAfter));
            problems.write(request, response, HttpStatus.TOO_MANY_REQUESTS, "RATE_LIMITED",
                    "Too many requests. Wait " + retryAfter + " s and try again.");
            return;
        }
        chain.doFilter(request, response);
    }

    private static boolean isWrite(String method) {
        return !("GET".equals(method) || "HEAD".equals(method) || "OPTIONS".equals(method));
    }
}
