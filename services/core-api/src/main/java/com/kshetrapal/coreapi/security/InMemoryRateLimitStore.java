package com.kshetrapal.coreapi.security;

import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;

/**
 * In-process {@link RateLimitStore}. Counters live in a bounded {@link ConcurrentHashMap}; stale entries are
 * pruned when the map grows past {@link #MAX_TRACKED_USERS}. Not shared between Core API instances — behind
 * multiple replicas the per-user limit becomes per-replica. For a shared limit, pick {@link RedisRateLimitStore}
 * or enforce it at the gateway (Kong).
 */
public class InMemoryRateLimitStore implements RateLimitStore {

    static final int MAX_TRACKED_USERS = 10_000;

    private final Map<String, Window> windows = new ConcurrentHashMap<>();

    private record Window(long minute, AtomicInteger all, AtomicInteger writes) {
        Window(long minute) {
            this(minute, new AtomicInteger(), new AtomicInteger());
        }
    }

    @Override
    public Counts increment(String subject, boolean write, long minute) {
        Window w = windows.compute(subject,
                (k, old) -> old == null || old.minute() != minute ? new Window(minute) : old);
        int all = w.all().incrementAndGet();
        int writes = write ? w.writes().incrementAndGet() : w.writes().get();
        if (windows.size() > MAX_TRACKED_USERS) {
            windows.values().removeIf(old -> old.minute() != minute);
        }
        return new Counts(all, writes);
    }
}
