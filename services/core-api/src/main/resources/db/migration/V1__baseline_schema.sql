-- Kshetrapal Phase 6 – baseline business schema (PostgreSQL 18 + PostGIS).
--
-- Coordinate reference system: every geometry is EPSG:4326 (WGS 84, longitude/latitude order).
-- Areas are geodesic (computed on the WGS 84 spheroid via ::geography), never from degrees.
--
-- Rules enforced here (defence in depth; the application validates first):
--   * parcel boundaries are valid, non-empty MultiPolygons in EPSG:4326
--   * a risk probability, score and band exist ONLY for COMPLETED assessments
--   * at most one officer decision per assessment and per loan application
--   * audit events are append-only

CREATE EXTENSION IF NOT EXISTS postgis;

-- ── parcels ────────────────────────────────────────────────────────────────────────────────
CREATE TABLE parcels (
    id                 BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    parcel_id          VARCHAR(64)                   NOT NULL,
    boundary           geometry(MultiPolygon, 4326)  NOT NULL,
    centroid           geometry(Point, 4326)         NOT NULL,
    geodesic_area_ha   NUMERIC(12, 4)                NOT NULL,
    recorded_area_ha   NUMERIC(12, 4),
    state_name         VARCHAR(100),
    district_name      VARCHAR(100),
    village_name       VARCHAR(100),
    soil_type          VARCHAR(20),
    created_at         TIMESTAMPTZ                   NOT NULL DEFAULT now(),
    updated_at         TIMESTAMPTZ                   NOT NULL DEFAULT now(),
    CONSTRAINT uq_parcels_parcel_id UNIQUE (parcel_id),
    CONSTRAINT ck_parcels_parcel_id_format CHECK (parcel_id ~ '^[A-Za-z0-9._:-]+$'),
    CONSTRAINT ck_parcels_boundary_valid CHECK (ST_IsValid(boundary) AND NOT ST_IsEmpty(boundary)),
    CONSTRAINT ck_parcels_geodesic_area CHECK (geodesic_area_ha > 0),
    CONSTRAINT ck_parcels_recorded_area CHECK (recorded_area_ha IS NULL OR recorded_area_ha > 0),
    CONSTRAINT ck_parcels_soil_type CHECK (soil_type IS NULL OR
        soil_type IN ('ALLUVIAL', 'BLACK_COTTON', 'RED_LATERITE', 'ARID_SANDY'))
);
CREATE INDEX ix_parcels_boundary ON parcels USING GIST (boundary);
CREATE INDEX ix_parcels_district ON parcels (district_name);

COMMENT ON COLUMN parcels.boundary IS 'Parcel boundary, EPSG:4326 (lon/lat), validated before insert';
COMMENT ON COLUMN parcels.geodesic_area_ha IS 'ST_Area(boundary::geography) / 10000 at registration';
COMMENT ON COLUMN parcels.recorded_area_ha IS 'Area recorded by the lender (optional, as supplied)';

-- ── loan applications ─────────────────────────────────────────────────────────────────────
CREATE TABLE loan_applications (
    id                       BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    application_id           UUID           NOT NULL,
    parcel_ref               BIGINT         NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    loan_amount_inr          NUMERIC(14, 2) NOT NULL,
    scale_of_finance_inr_ha  NUMERIC(12, 2),
    loan_to_sof_ratio        NUMERIC(8, 4),
    financed_crop            VARCHAR(20),
    financed_season          VARCHAR(16)    NOT NULL,
    status                   VARCHAR(32)    NOT NULL,
    created_at               TIMESTAMPTZ    NOT NULL DEFAULT now(),
    updated_at               TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT uq_loan_applications_application_id UNIQUE (application_id),
    CONSTRAINT ck_loan_applications_amount CHECK (loan_amount_inr > 0),
    CONSTRAINT ck_loan_applications_sof CHECK (scale_of_finance_inr_ha IS NULL OR scale_of_finance_inr_ha > 0),
    CONSTRAINT ck_loan_applications_ratio CHECK (loan_to_sof_ratio IS NULL OR (loan_to_sof_ratio > 0 AND loan_to_sof_ratio <= 5)),
    CONSTRAINT ck_loan_applications_ratio_or_sof CHECK (scale_of_finance_inr_ha IS NOT NULL OR loan_to_sof_ratio IS NOT NULL),
    CONSTRAINT ck_loan_applications_season CHECK (financed_season ~ '^(KHARIF_[0-9]{4}|RABI_[0-9]{4}_[0-9]{2})$'),
    -- Workflow states only. There is deliberately no APPROVED / REJECTED state: Kshetrapal never decides loans;
    -- officer decisions are recorded separately in officer_decisions.
    CONSTRAINT ck_loan_applications_status CHECK (status IN
        ('ASSESSED', 'ASSESSMENT_INCOMPLETE', 'ASSESSMENT_FAILED', 'DECISION_RECORDED'))
);
CREATE INDEX ix_loan_applications_parcel ON loan_applications (parcel_ref);
CREATE INDEX ix_loan_applications_status ON loan_applications (status);

-- ── assessments ───────────────────────────────────────────────────────────────────────────
CREATE TABLE assessments (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    assessment_id         UUID         NOT NULL,
    loan_application_ref  BIGINT       REFERENCES loan_applications (id) ON DELETE RESTRICT,
    parcel_ref            BIGINT       NOT NULL REFERENCES parcels (id) ON DELETE RESTRICT,
    status                VARCHAR(24)  NOT NULL,
    error_code            VARCHAR(64),
    risk_probability      NUMERIC(9, 6),
    risk_score            SMALLINT,
    risk_band             VARCHAR(8),
    model_version         VARCHAR(64),
    uses_synthetic_data   BOOLEAN,
    engine_assessment_id  VARCHAR(64)  NOT NULL,
    engine_response       JSONB        NOT NULL,
    idempotency_key       VARCHAR(128),
    request_fingerprint   CHAR(64),
    created_at            TIMESTAMPTZ  NOT NULL DEFAULT now(),
    CONSTRAINT uq_assessments_assessment_id UNIQUE (assessment_id),
    CONSTRAINT uq_assessments_idempotency_key UNIQUE (idempotency_key),
    CONSTRAINT ck_assessments_status CHECK (status IN ('COMPLETED', 'PARTIALLY_AVAILABLE', 'FAILED')),
    CONSTRAINT ck_assessments_probability CHECK (risk_probability IS NULL OR risk_probability BETWEEN 0 AND 1),
    CONSTRAINT ck_assessments_score CHECK (risk_score IS NULL OR risk_score BETWEEN 0 AND 100),
    CONSTRAINT ck_assessments_band CHECK (risk_band IS NULL OR risk_band IN ('Low', 'Medium', 'High')),
    -- A score exists if and only if the engine completed the assessment.
    CONSTRAINT ck_assessments_score_only_when_completed CHECK (
        (status = 'COMPLETED' AND risk_probability IS NOT NULL AND risk_score IS NOT NULL
             AND risk_band IS NOT NULL AND model_version IS NOT NULL)
        OR
        (status <> 'COMPLETED' AND risk_probability IS NULL AND risk_score IS NULL AND risk_band IS NULL)),
    CONSTRAINT ck_assessments_error_code CHECK ((status = 'COMPLETED') = (error_code IS NULL)),
    CONSTRAINT ck_assessments_engine_response CHECK (jsonb_typeof(engine_response) = 'object'),
    CONSTRAINT ck_assessments_idempotency CHECK ((idempotency_key IS NULL) = (request_fingerprint IS NULL))
);
CREATE INDEX ix_assessments_parcel_created ON assessments (parcel_ref, created_at DESC);
CREATE INDEX ix_assessments_application ON assessments (loan_application_ref);
CREATE INDEX ix_assessments_status_created ON assessments (status, created_at DESC);
CREATE INDEX ix_assessments_band ON assessments (risk_band);
CREATE INDEX ix_assessments_created ON assessments (created_at DESC);

COMMENT ON COLUMN assessments.engine_response IS 'Complete, unmodified assessment response from the Python engine';

-- ── officer decisions (recorded by humans; never generated by Kshetrapal) ─────────────────────
CREATE TABLE officer_decisions (
    id                    BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    decision_id           UUID          NOT NULL,
    assessment_ref        BIGINT        NOT NULL REFERENCES assessments (id) ON DELETE RESTRICT,
    loan_application_ref  BIGINT        NOT NULL REFERENCES loan_applications (id) ON DELETE RESTRICT,
    decision              VARCHAR(32)   NOT NULL,
    is_override           BOOLEAN       NOT NULL,
    override_reason       VARCHAR(2000),
    comments              VARCHAR(4000) NOT NULL,
    officer_id            VARCHAR(128)  NOT NULL,
    officer_verified      BOOLEAN       NOT NULL DEFAULT FALSE,
    decided_at            TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT uq_officer_decisions_decision_id UNIQUE (decision_id),
    CONSTRAINT uq_officer_decisions_assessment UNIQUE (assessment_ref),
    CONSTRAINT uq_officer_decisions_application UNIQUE (loan_application_ref),
    CONSTRAINT ck_officer_decisions_decision CHECK (decision IN
        ('APPROVE', 'REJECT', 'REFER_FOR_REVIEW', 'REQUEST_MORE_INFORMATION')),
    CONSTRAINT ck_officer_decisions_comments CHECK (length(btrim(comments)) > 0),
    CONSTRAINT ck_officer_decisions_override CHECK (NOT is_override OR
        (override_reason IS NOT NULL AND length(btrim(override_reason)) > 0))
);

COMMENT ON COLUMN officer_decisions.officer_verified IS
    'FALSE until authentication (Keycloak) exists: officer_id is caller-supplied and unverified';

-- ── audit events (append-only) ────────────────────────────────────────────────────────────
CREATE TABLE audit_events (
    id              BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    event_id        UUID          NOT NULL,
    event_type      VARCHAR(64)   NOT NULL,
    entity_type     VARCHAR(32)   NOT NULL,
    entity_id       VARCHAR(64)   NOT NULL,
    actor_id        VARCHAR(128)  NOT NULL,
    actor_verified  BOOLEAN       NOT NULL,
    request_id      VARCHAR(64),
    details         JSONB         NOT NULL DEFAULT '{}'::jsonb,
    occurred_at     TIMESTAMPTZ   NOT NULL DEFAULT now(),
    CONSTRAINT uq_audit_events_event_id UNIQUE (event_id),
    CONSTRAINT ck_audit_events_type CHECK (event_type IN
        ('PARCEL_REGISTERED', 'ASSESSMENT_CREATED', 'ASSESSMENT_ENGINE_FAILURE', 'OFFICER_DECISION_RECORDED')),
    CONSTRAINT ck_audit_events_details CHECK (jsonb_typeof(details) = 'object')
);
CREATE INDEX ix_audit_events_entity ON audit_events (entity_type, entity_id, occurred_at);
CREATE INDEX ix_audit_events_type ON audit_events (event_type, occurred_at);

CREATE FUNCTION audit_events_append_only() RETURNS trigger
    LANGUAGE plpgsql AS
$$
BEGIN
    RAISE EXCEPTION 'audit_events is append-only (% not allowed)', TG_OP;
END;
$$;

CREATE TRIGGER trg_audit_events_append_only
    BEFORE UPDATE OR DELETE ON audit_events
    FOR EACH ROW EXECUTE FUNCTION audit_events_append_only();

CREATE TRIGGER trg_audit_events_no_truncate
    BEFORE TRUNCATE ON audit_events
    FOR EACH STATEMENT EXECUTE FUNCTION audit_events_append_only();
