package com.sarjan.coreapi.security;

import jakarta.validation.constraints.Min;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Per-user request limits for the API ({@code sarjan.rate-limit.*}, Phase 9). Counted per Keycloak subject in a
 * one-minute fixed window, in process memory (one Core API instance; a gateway takes this over in production).
 *
 * @param enabled           switch for the limiter
 * @param requestsPerMinute all authenticated {@code /api/**} requests of one user
 * @param writesPerMinute   state-changing requests (POST) of one user: parcel registration, assessments (each
 *                          calls the engine) and decisions
 */
@Validated
@ConfigurationProperties("sarjan.rate-limit")
public record RateLimitProperties(boolean enabled, @Min(1) int requestsPerMinute, @Min(1) int writesPerMinute) {
}
