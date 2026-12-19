package com.kshetrapal.coreapi.security;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Clock;
import java.time.Instant;
import java.time.ZoneOffset;
import java.util.List;
import org.junit.jupiter.api.AfterEach;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockFilterChain;
import org.springframework.mock.web.MockHttpServletRequest;
import org.springframework.mock.web.MockHttpServletResponse;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import tools.jackson.databind.ObjectMapper;

class UserRateLimitFilterTest {

    private static final Instant START = Instant.parse("2026-12-17T10:00:05Z");

    private final MutableClock clock = new MutableClock(START);
    private final UserRateLimitFilter filter = new UserRateLimitFilter(
            new RateLimitProperties(true, RateLimitProperties.Store.MEMORY, 5, 2),
            new InMemoryRateLimitStore(), new SecurityProblemWriter(new ObjectMapper()), clock);

    @AfterEach
    void clear() {
        SecurityContextHolder.clearContext();
    }

    private static void authenticate(String sub) {
        Jwt jwt = Jwt.withTokenValue("t").header("alg", "RS256").subject(sub).claim("aud", List.of("kshetrapal-backend")).build();
        SecurityContextHolder.getContext().setAuthentication(new JwtAuthenticationToken(jwt, List.of(), sub));
    }

    private MockHttpServletResponse call(String method, String uri) throws Exception {
        MockHttpServletRequest req = new MockHttpServletRequest(method, uri);
        MockHttpServletResponse res = new MockHttpServletResponse();
        MockFilterChain chain = new MockFilterChain();
        filter.doFilter(req, res, chain);
        if (chain.getRequest() != null) {
            res.setStatus(200);   // reached the application
        }
        return res;
    }

    @Test
    void writesAreLimitedPerUserAndWindow() throws Exception {
        authenticate("officer-a");
        assertThat(call("POST", "/api/v1/assessments").getStatus()).isEqualTo(200);
        assertThat(call("POST", "/api/v1/assessments").getStatus()).isEqualTo(200);
        MockHttpServletResponse limited = call("POST", "/api/v1/assessments");
        assertThat(limited.getStatus()).isEqualTo(429);
        assertThat(limited.getHeader("Retry-After")).isEqualTo("55");
        assertThat(limited.getContentAsString()).contains("\"code\":\"RATE_LIMITED\"").doesNotContain("officer-a");
        assertThat(call("GET", "/api/v1/assessments").getStatus()).isEqualTo(200);   // reads still allowed

        authenticate("officer-b");   // another user has its own budget
        assertThat(call("POST", "/api/v1/assessments").getStatus()).isEqualTo(200);

        clock.now = START.plusSeconds(60);   // next window
        authenticate("officer-a");
        assertThat(call("POST", "/api/v1/assessments").getStatus()).isEqualTo(200);
    }

    @Test
    void allRequestsAreLimitedIncludingOnesThatWillBeDenied() throws Exception {
        authenticate("analyst");
        for (int i = 0; i < 5; i++) {
            assertThat(call("GET", "/api/v1/audit-events").getStatus()).isEqualTo(200);
        }
        assertThat(call("GET", "/api/v1/audit-events").getStatus()).isEqualTo(429);
    }

    @Test
    void unauthenticatedAndNonApiRequestsAreNotCounted() throws Exception {
        for (int i = 0; i < 10; i++) {
            assertThat(call("POST", "/api/v1/assessments").getStatus()).isEqualTo(200);   // 401 comes later in the chain
        }
        authenticate("officer-c");
        for (int i = 0; i < 10; i++) {
            assertThat(call("GET", "/actuator/health").getStatus()).isEqualTo(200);
        }
    }

    @Test
    void disabledLimiterPassesEverything() throws Exception {
        UserRateLimitFilter off = new UserRateLimitFilter(
                new RateLimitProperties(false, RateLimitProperties.Store.MEMORY, 1, 1),
                new InMemoryRateLimitStore(), new SecurityProblemWriter(new ObjectMapper()), clock);
        authenticate("officer-d");
        for (int i = 0; i < 3; i++) {
            MockFilterChain chain = new MockFilterChain();
            off.doFilter(new MockHttpServletRequest("POST", "/api/v1/parcels"), new MockHttpServletResponse(), chain);
            assertThat(chain.getRequest()).isNotNull();
        }
    }

    private static final class MutableClock extends Clock {
        Instant now;

        MutableClock(Instant now) {
            this.now = now;
        }

        @Override
        public ZoneOffset getZone() {
            return ZoneOffset.UTC;
        }

        @Override
        public Clock withZone(java.time.ZoneId zone) {
            return this;
        }

        @Override
        public Instant instant() {
            return now;
        }
    }
}
