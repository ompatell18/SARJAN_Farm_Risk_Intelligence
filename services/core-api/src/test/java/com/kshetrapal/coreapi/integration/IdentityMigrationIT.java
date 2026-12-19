package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.util.List;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.Test;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.jdbc.datasource.DriverManagerDataSource;

/**
 * V2 (authenticated identity) on a database that already holds Phase 6 data: existing audit events and
 * decisions must come through unchanged, still unverified and never attributed to an authenticated user.
 */
class IdentityMigrationIT extends IntegrationTestBase {

    private JdbcClient freshDatabase(String name) {
        jdbc.sql("CREATE DATABASE " + name).update();
        DriverManagerDataSource ds = new DriverManagerDataSource(
                POSTGIS.getJdbcUrl().replace("/kshetrapal_test", "/" + name), POSTGIS.getUsername(), POSTGIS.getPassword());
        Flyway.configure().dataSource(ds).locations("classpath:db/migration").target("1").load().migrate();
        return JdbcClient.create(ds);
    }

    @Test
    void phase6RowsSurviveTheIdentityMigrationUnchanged() {
        String db = "legacy_" + UUID.randomUUID().toString().replace("-", "").substring(0, 12);
        JdbcClient legacy = freshDatabase(db);

        long parcel = legacy.sql("""
                INSERT INTO parcels (parcel_id, boundary, centroid, geodesic_area_ha)
                VALUES ('LEGACY-1', ST_Multi(ST_GeomFromText(:w, 4326)), ST_Centroid(ST_GeomFromText(:w, 4326)), 1.1)
                RETURNING id""").param("w", polygon(0.6)).query(Long.class).single();
        long app = legacy.sql("""
                INSERT INTO loan_applications (application_id, parcel_ref, loan_amount_inr, loan_to_sof_ratio,
                                               financed_season, status)
                VALUES (gen_random_uuid(), :p, 50000, 1.0, 'RABI_2023_24', 'DECISION_RECORDED') RETURNING id""")
                .param("p", parcel).query(Long.class).single();
        long assessment = legacy.sql("""
                INSERT INTO assessments (assessment_id, parcel_ref, loan_application_ref, status, risk_probability,
                                         risk_score, risk_band, model_version, engine_assessment_id, engine_response)
                VALUES (gen_random_uuid(), :p, :a, 'COMPLETED', 0.06, 6, 'Low', '3.0.0-xgboost-f101f302', 'e1',
                        '{"status":"completed"}'::jsonb) RETURNING id""")
                .param("p", parcel).param("a", app).query(Long.class).single();
        legacy.sql("""
                INSERT INTO officer_decisions (decision_id, assessment_ref, loan_application_ref, decision, is_override,
                                               comments, officer_id, officer_verified)
                VALUES (gen_random_uuid(), :s, :a, 'APPROVE', FALSE, 'Phase 6 decision', 'officer.a', FALSE)""")
                .param("s", assessment).param("a", app).update();
        legacy.sql("""
                INSERT INTO audit_events (event_id, event_type, entity_type, entity_id, actor_id, actor_verified,
                                          request_id, details)
                VALUES (gen_random_uuid(), 'OFFICER_DECISION_RECORDED', 'ASSESSMENT', 'a-1', 'unauthenticated', FALSE,
                        'req-legacy', '{"officerIdClaimed":"officer.a","officerVerified":false}'::jsonb),
                       (gen_random_uuid(), 'PARCEL_REGISTERED', 'PARCEL', 'LEGACY-1', 'unauthenticated', FALSE,
                        NULL, '{}'::jsonb)""").update();

        List<String> auditBefore = legacy.sql("SELECT to_jsonb(e)::text FROM audit_events e ORDER BY id").query(String.class).list();
        List<String> decisionsBefore = legacy.sql("SELECT to_jsonb(d)::text FROM officer_decisions d ORDER BY id").query(String.class).list();

        DriverManagerDataSource ds = new DriverManagerDataSource(
                POSTGIS.getJdbcUrl().replace("/kshetrapal_test", "/" + db), POSTGIS.getUsername(), POSTGIS.getPassword());
        Flyway.configure().dataSource(ds).locations("classpath:db/migration").load().migrate();

        assertThat(legacy.sql("SELECT (to_jsonb(e) - 'actor_roles' - 'outcome')::text FROM audit_events e ORDER BY id")
                .query(String.class).list()).isEqualTo(auditBefore);
        assertThat(legacy.sql("SELECT (to_jsonb(d) - 'officer_username' - 'officer_roles')::text FROM officer_decisions d ORDER BY id")
                .query(String.class).list()).isEqualTo(decisionsBefore);
        assertThat(legacy.sql("""
                SELECT count(*) FROM audit_events WHERE actor_id = 'unauthenticated' AND NOT actor_verified
                AND actor_roles IS NULL AND outcome IS NULL""").query(Long.class).single()).isEqualTo(2);
        assertThat(legacy.sql("""
                SELECT count(*) FROM officer_decisions WHERE officer_id = 'officer.a' AND NOT officer_verified
                AND officer_username IS NULL AND officer_roles IS NULL""").query(Long.class).single()).isEqualTo(1);

        // the audit table is still append-only after V2
        assertThatThrownBy(() -> legacy.sql("UPDATE audit_events SET actor_roles = 'ADMIN'").update())
                .hasMessageContaining("append-only");
        assertThatThrownBy(() -> legacy.sql("UPDATE audit_events SET actor_verified = TRUE").update())
                .hasMessageContaining("append-only");
    }

    @Test
    void verifiedRowsMustCarryRolesAndOutcome() {
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO audit_events (event_id, event_type, entity_type, entity_id, actor_id, actor_verified, details)
                VALUES (gen_random_uuid(), 'PARCEL_REGISTERED', 'PARCEL', 'x', 'some-sub', TRUE, '{}'::jsonb)""").update())
                .hasMessageContaining("ck_audit_events_verified_actor");
        assertThatThrownBy(() -> jdbc.sql("""
                INSERT INTO audit_events (event_id, event_type, entity_type, entity_id, actor_id, actor_verified,
                                          actor_roles, outcome, details)
                VALUES (gen_random_uuid(), 'PARCEL_REGISTERED', 'PARCEL', 'x', 'some-sub', TRUE, 'ADMIN', 'MAYBE', '{}'::jsonb)""")
                .update()).hasMessageContaining("ck_audit_events_outcome");
        jdbc.sql("""
                INSERT INTO audit_events (event_id, event_type, entity_type, entity_id, actor_id, actor_verified,
                                          actor_roles, outcome, details)
                VALUES (gen_random_uuid(), 'ACCESS_DENIED', 'ENDPOINT', 'GET /api/v1/audit-events', 'some-sub', TRUE,
                        'LOAN_OFFICER', 'DENIED', '{}'::jsonb)""").update();
    }
}
