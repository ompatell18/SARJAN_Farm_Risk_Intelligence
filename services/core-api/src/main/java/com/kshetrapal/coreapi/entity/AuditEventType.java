package com.kshetrapal.coreapi.entity;

/** Audited business actions (kept in sync with ck_audit_events_type). */
public enum AuditEventType {
    PARCEL_REGISTERED,
    ASSESSMENT_CREATED,
    ASSESSMENT_ENGINE_FAILURE,
    OFFICER_DECISION_RECORDED,
    /** An authenticated user was refused an action (HTTP 403). */
    ACCESS_DENIED
}
