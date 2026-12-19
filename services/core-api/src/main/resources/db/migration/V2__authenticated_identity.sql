-- Kshetrapal Phase 7 – authenticated identity for officer decisions and audit events.
--
-- Rows written before Phase 7 are NOT modified: they keep actor_id / officer_id as recorded, *_verified = FALSE,
-- and NULL in the new columns. Adding nullable columns without defaults rewrites no rows and fires no
-- UPDATE trigger, so the append-only audit rule is preserved. Identity is the Keycloak subject (sub).

-- ── officer decisions ─────────────────────────────────────────────────────────────────────
ALTER TABLE officer_decisions
    ADD COLUMN officer_username VARCHAR(128),
    ADD COLUMN officer_roles    VARCHAR(200);

-- A verified decision must say which roles the officer held when deciding.
ALTER TABLE officer_decisions
    ADD CONSTRAINT ck_officer_decisions_verified_identity CHECK (NOT officer_verified OR officer_roles IS NOT NULL);

COMMENT ON COLUMN officer_decisions.officer_id IS
    'Phase 7+: Keycloak subject (sub) of the validated token. Rows with officer_verified = FALSE predate authentication';
COMMENT ON COLUMN officer_decisions.officer_username IS 'preferred_username at decision time (display only)';
COMMENT ON COLUMN officer_decisions.officer_roles IS 'Kshetrapal roles held at decision time, comma-separated';

-- ── audit events ──────────────────────────────────────────────────────────────────────────
ALTER TABLE audit_events
    ADD COLUMN actor_roles VARCHAR(200),
    ADD COLUMN outcome     VARCHAR(16);

ALTER TABLE audit_events
    ADD CONSTRAINT ck_audit_events_outcome CHECK (outcome IS NULL OR outcome IN ('SUCCESS', 'FAILURE', 'DENIED'));

-- Every verified (authenticated) event records the actor's roles and the outcome.
ALTER TABLE audit_events
    ADD CONSTRAINT ck_audit_events_verified_actor CHECK (NOT actor_verified OR (actor_roles IS NOT NULL AND outcome IS NOT NULL));

ALTER TABLE audit_events DROP CONSTRAINT ck_audit_events_type;
ALTER TABLE audit_events
    ADD CONSTRAINT ck_audit_events_type CHECK (event_type IN
        ('PARCEL_REGISTERED', 'ASSESSMENT_CREATED', 'ASSESSMENT_ENGINE_FAILURE', 'OFFICER_DECISION_RECORDED',
         'ACCESS_DENIED'));

CREATE INDEX ix_audit_events_occurred ON audit_events (occurred_at DESC);
CREATE INDEX ix_audit_events_actor ON audit_events (actor_id, occurred_at DESC);
CREATE INDEX ix_officer_decisions_decided ON officer_decisions (decided_at DESC);

COMMENT ON COLUMN audit_events.actor_id IS
    'Phase 7+: Keycloak subject (sub). "unauthenticated" on rows written before authentication existed';
COMMENT ON COLUMN audit_events.actor_roles IS 'Kshetrapal roles of the actor, comma-separated (NULL before Phase 7)';
COMMENT ON COLUMN audit_events.outcome IS 'SUCCESS / FAILURE / DENIED (NULL before Phase 7)';
