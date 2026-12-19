package com.kshetrapal.coreapi.audit;

/** Result of an audited action (column audit_events.outcome; NULL on rows written before Phase 7). */
public enum AuditOutcome {
    SUCCESS,
    FAILURE,
    DENIED
}
