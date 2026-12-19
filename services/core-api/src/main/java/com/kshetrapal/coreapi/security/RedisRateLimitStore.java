package com.kshetrapal.coreapi.security;

import java.time.Duration;
import org.springframework.data.redis.core.StringRedisTemplate;

/**
 * Redis-backed {@link RateLimitStore}: INCR on a per-subject key with a 120 s TTL (two windows) so expired
 * counters are reclaimed automatically. Shared across Core API replicas so the per-user limit is global.
 *
 * <p>Enabled by {@code kshetrapal.rate-limit.store=redis}. Needs Spring Data Redis configured via
 * {@code spring.data.redis.host} / {@code spring.data.redis.port} / {@code spring.data.redis.password}.
 */
public class RedisRateLimitStore implements RateLimitStore {

    private static final Duration KEY_TTL = Duration.ofSeconds(120);
    private static final String PREFIX = "kshetrapal:rl:";

    private final StringRedisTemplate redis;

    public RedisRateLimitStore(StringRedisTemplate redis) {
        this.redis = redis;
    }

    @Override
    public Counts increment(String subject, boolean write, long minute) {
        String allKey = PREFIX + "all:" + minute + ":" + subject;
        Long all = redis.opsForValue().increment(allKey);
        if (all != null && all == 1L) {
            redis.expire(allKey, KEY_TTL);
        }
        int writes = 0;
        if (write) {
            String writeKey = PREFIX + "w:" + minute + ":" + subject;
            Long w = redis.opsForValue().increment(writeKey);
            if (w != null && w == 1L) {
                redis.expire(writeKey, KEY_TTL);
            }
            writes = w == null ? 0 : w.intValue();
        }
        return new Counts(all == null ? 0 : all.intValue(), writes);
    }
}
