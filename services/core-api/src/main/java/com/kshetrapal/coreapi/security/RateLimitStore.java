package com.kshetrapal.coreapi.security;

/**
 * Backing store for {@link UserRateLimitFilter}. Two implementations: {@link InMemoryRateLimitStore}
 * (one Core API instance, per-replica counters) and {@link RedisRateLimitStore} (shared counters across
 * replicas). Selected by {@code kshetrapal.rate-limit.store} (memory | redis).
 */
public interface RateLimitStore {

    /**
     * Increments the per-subject counters for the current one-minute window and returns their new values.
     *
     * @param subject Keycloak {@code sub} claim of the caller
     * @param write   true for state-changing HTTP methods (POST, PUT, DELETE, PATCH)
     * @param minute  epoch-minute of the current window
     * @return the post-increment counts
     */
    Counts increment(String subject, boolean write, long minute);

    /** Post-increment counts for the current minute window. */
    record Counts(int all, int writes) { }
}
