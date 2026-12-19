package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.dao.DataAccessException;

/** The database itself enforces the critical rules, independent of the Java code. */
class SchemaConstraintsIT extends IntegrationTestBase {

    private long insertParcel(String parcelId) {
        return jdbc.sql("""
                INSERT INTO parcels (parcel_id, boundary, centroid, geodesic_area_ha)
                VALUES (:id, ST_Multi(ST_GeomFromText(:wkt, 4326)), ST_Centroid(ST_GeomFromText(:wkt, 4326)), 1.1)
                RETURNING id
                """).param("id", parcelId).param("wkt", polygon(0.5)).query(Long.class).single();
    }

    private long insertApplication(long parcelRef) {
        return jdbc.sql("""
                INSERT INTO loan_applications (application_id, parcel_ref, loan_amount_inr, loan_to_sof_ratio,
                                               financed_season, status)
                VALUES (:uuid, :p, 50000, 1.0, 'RABI_2023_24', 'ASSESSED') RETURNING id
                """).param("uuid", UUID.randomUUID()).param("p", parcelRef).query(Long.class).single();
    }

    private void insertAssessment(long parcelRef, String status, Integer score, String band, String errorCode) {
        jdbc.sql("""
                INSERT INTO assessments (assessment_id, parcel_ref, status, error_code, risk_probability, risk_score,
                                         risk_band, model_version, engine_assessment_id, engine_response)
                VALUES (:uuid, :p, :status, :err, :prob, :score, :band, :mv, 'abc', '{"status":"x"}'::jsonb)
                """).param("uuid", UUID.randomUUID()).param("p", parcelRef).param("status", status)
                .param("err", errorCode).param("prob", score == null ? null : score / 100.0).param("score", score)
                .param("band", band).param("mv", score == null ? null : "3.0.0").update();
    }

    @Test
    void migrationsCreateSchemaWithPostgis() {
        assertThat(jdbc.sql("SELECT extversion FROM pg_extension WHERE extname = 'postgis'").query(String.class).single())
                .startsWith("3.");
        assertThat(jdbc.sql("SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public' AND table_name IN "
                + "('parcels','loan_applications','assessments','officer_decisions','audit_events')").query(Long.class).single())
                .isEqualTo(5);
        assertThat(jdbc.sql("SELECT Find_SRID('public', 'parcels', 'boundary')").query(Integer.class).single()).isEqualTo(4326);
        assertThat(jdbc.sql("SELECT success FROM flyway_schema_history WHERE version = '1'").query(Boolean.class).single()).isTrue();
    }

    @Test
    void invalidGeometryAndDuplicateParcelIdsAreRejected() {
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO parcels (parcel_id, boundary, centroid, geodesic_area_ha)
                VALUES (:id, ST_Multi(ST_GeomFromText('POLYGON((0 0, 1 1, 1 0, 0 1, 0 0))', 4326)),
                        ST_GeomFromText('POINT(0.5 0.5)', 4326), 1)
                """).param("id", uniqueParcelId()).update()).isInstanceOf(DataAccessException.class)
                .hasMessageContaining("ck_parcels_boundary_valid");

        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO parcels (parcel_id, boundary, centroid, geodesic_area_ha)
                VALUES (:id, ST_GeomFromText('POLYGON((0 0, 1 0, 1 1, 0 0))', 3857), ST_GeomFromText('POINT(0 0)', 4326), 1)
                """).param("id", uniqueParcelId()).update()).as("wrong SRID / type").isInstanceOf(DataAccessException.class);

        String id = uniqueParcelId();
        insertParcel(id);
        assertThatThrownBy(() -> insertParcel(id)).isInstanceOf(DataAccessException.class)
                .hasMessageContaining("uq_parcels_parcel_id");
    }

    @Test
    void scoreCanOnlyExistForCompletedAssessments() {
        long p = insertParcel(uniqueParcelId());
        insertAssessment(p, "COMPLETED", 6, "Low", null);
        insertAssessment(p, "PARTIALLY_AVAILABLE", null, null, "INSUFFICIENT_INDICATOR_DATA");

        assertThatThrownBy(() -> insertAssessment(p, "PARTIALLY_AVAILABLE", 40, "Medium", "INSUFFICIENT_INDICATOR_DATA"))
                .hasMessageContaining("ck_assessments_score_only_when_completed");
        assertThatThrownBy(() -> insertAssessment(p, "FAILED", 40, "Medium", "INVALID_GEOMETRY"))
                .hasMessageContaining("ck_assessments_score_only_when_completed");
        assertThatThrownBy(() -> insertAssessment(p, "COMPLETED", null, null, null))
                .hasMessageContaining("ck_assessments_score_only_when_completed");
        assertThatThrownBy(() -> insertAssessment(p, "FAILED", null, null, null))
                .hasMessageContaining("ck_assessments_error_code");
        assertThatThrownBy(() -> insertAssessment(p, "APPROVED", null, null, "X"))
                .hasMessageContaining("ck_assessments_status");
    }

    @Test
    void loanApplicationsHaveNoApprovalStateAndValidTerms() {
        long p = insertParcel(uniqueParcelId());
        insertApplication(p);
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO loan_applications (application_id, parcel_ref, loan_amount_inr, loan_to_sof_ratio,
                                               financed_season, status)
                VALUES (gen_random_uuid(), :p, 50000, 1.0, 'RABI_2023_24', 'APPROVED')
                """).param("p", p).update()).hasMessageContaining("ck_loan_applications_status");
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO loan_applications (application_id, parcel_ref, loan_amount_inr, financed_season, status)
                VALUES (gen_random_uuid(), :p, 50000, 'RABI_2023_24', 'ASSESSED')
                """).param("p", p).update()).hasMessageContaining("ck_loan_applications_ratio_or_sof");
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO loan_applications (application_id, parcel_ref, loan_amount_inr, loan_to_sof_ratio, financed_season, status)
                VALUES (gen_random_uuid(), 999999999, 50000, 1, 'RABI_2023_24', 'ASSESSED')
                """).update()).as("foreign key").isInstanceOf(DataAccessException.class);
    }

    @Test
    void overrideNeedsReasonAndAuditIsAppendOnly() {
        long p = insertParcel(uniqueParcelId());
        long app = insertApplication(p);
        insertAssessment(p, "COMPLETED", 80, "High", null);
        long assessment = jdbc.sql("SELECT max(id) FROM assessments WHERE parcel_ref = :p").param("p", p)
                .query(Long.class).single();
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO officer_decisions (decision_id, assessment_ref, loan_application_ref, decision, is_override,
                                               comments, officer_id)
                VALUES (gen_random_uuid(), :a, :app, 'APPROVE', TRUE, 'ok', 'o1')
                """).param("a", assessment).param("app", app).update())
                .hasMessageContaining("ck_officer_decisions_override");

        jdbc.sql("""
                INSERT INTO audit_events (event_id, event_type, entity_type, entity_id, actor_id, actor_verified)
                VALUES (gen_random_uuid(), 'PARCEL_REGISTERED', 'PARCEL', 'x', 'unauthenticated', FALSE)
                """).update();
        assertThatThrownBy(() -> jdbc.sql("UPDATE audit_events SET actor_id = 'someone'").update())
                .hasMessageContaining("append-only");
        assertThatThrownBy(() -> jdbc.sql("DELETE FROM audit_events").update()).hasMessageContaining("append-only");
        assertThatThrownBy(() -> jdbc.sql("TRUNCATE audit_events").update()).hasMessageContaining("append-only");
    }
}
