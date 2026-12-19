package com.kshetrapal.coreapi.security;

import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Per-user request limits for the API ({@code kshetrapal.rate-limit.*}, Phase 9). Counted per Keycloak subject in a
 * one-minute fixed window. {@link Store#MEMORY} keeps counters in-process (one Core API instance;
 * per-replica behind a load balancer). {@link Store#REDIS} shares counters across replicas and needs
 * {@code spring.data.redis.*} configured.
 *
 * @param enabled           switch for the limiter
 * @param store             where counters live
 * @param requestsPerMinute all authenticated {@code /api/**} requests of one user
 * @param writesPerMinute   state-changing requests (POST/PUT/DELETE/PATCH) of one user
 */
@Validated
@ConfigurationProperties("kshetrapal.rate-limit")
public record RateLimitProperties(
        boolean enabled,
        @NotNull Store store,
        @Min(1) int requestsPerMinute,
        @Min(1) int writesPerMinute) {

    public enum Store { MEMORY, REDIS }
}
