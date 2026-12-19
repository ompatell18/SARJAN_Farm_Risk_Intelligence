package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.DriverManager;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;
import javax.sql.DataSource;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.core.simple.JdbcClient;

/**
 * Phase 9 (H1): db/roles/least_privilege_runtime_role.sql gives the runtime account exactly the rights the API
 * needs, the application really connects as that account, and Flyway uses the separate owner account.
 */
class LeastPrivilegeRoleIT extends IntegrationTestBase {

    @Autowired
    DataSource applicationDataSource;

    @Test
    void applicationConnectsAsTheRuntimeRoleAndFlywayAsTheOwner() {
        JdbcClient app = JdbcClient.create(applicationDataSource);
        assertThat(app.sql("SELECT current_user").query(String.class).single()).isEqualTo(RUNTIME_ROLE);
        assertThat(app.sql("SELECT session_user").query(String.class).single()).isEqualTo(RUNTIME_ROLE);
        assertThat(jdbc.sql("SELECT DISTINCT installed_by FROM flyway_schema_history").query(String.class).list())
                .containsExactly(POSTGIS.getUsername());
    }

    @Test
    void scriptIsIdempotentAndKeepsLogin() throws Exception {
        String script = new ClassPathResource("db/roles/least_privilege_runtime_role.sql").getContentAsString(StandardCharsets.UTF_8);
        try (Connection c = OWNER.getConnection(); Statement s = c.createStatement()) {
            s.execute(script);
            s.execute(script);
        }
        try (Connection rt = runtime()) {
            assertThat(rt.isValid(2)).isTrue();
        }
    }

    @Test
    void runtimeRoleHasOnlyTheRightsTheApiNeeds() throws Exception {
        try (Connection rt = runtime(); Statement s = rt.createStatement()) {
            assertThat(bool(s, "SELECT rolsuper OR rolcreaterole OR rolcreatedb OR rolreplication OR rolbypassrls "
                    + "FROM pg_roles WHERE rolname = current_user")).isFalse();
            assertThat(bool(s, "SELECT count(*) = 0 FROM pg_class WHERE relowner = 'kshetrapal_runtime'::regrole")).as("owns nothing").isTrue();
            assertThat(bool(s, "SELECT has_schema_privilege(current_user, 'public', 'CREATE')")).isFalse();
            assertThat(bool(s, "SELECT has_database_privilege(current_user, current_database(), 'TEMP')")).isFalse();
            assertThat(bool(s, "SELECT has_database_privilege(current_user, current_database(), 'CREATE')")).isFalse();

            for (String table : new String[] {"parcels", "loan_applications", "assessments", "officer_decisions", "audit_events"}) {
                assertThat(bool(s, privilege(table, "SELECT"))).as(table + " SELECT").isTrue();
                assertThat(bool(s, privilege(table, "INSERT"))).as(table + " INSERT").isTrue();
                assertThat(bool(s, privilege(table, "UPDATE"))).as(table + " UPDATE").isEqualTo(table.equals("loan_applications"));
                for (String denied : new String[] {"DELETE", "TRUNCATE", "REFERENCES", "TRIGGER"}) {
                    assertThat(bool(s, privilege(table, denied))).as(table + " " + denied).isFalse();
                }
            }
            assertThat(bool(s, privilege("flyway_schema_history", "SELECT"))).isFalse();
            assertThat(bool(s, "SELECT bool_or(has_sequence_privilege(current_user, c.oid, 'USAGE')) "
                    + "FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind = 'S' AND n.nspname = 'public'")).isFalse();
        }
    }

    @Test
    void runtimeRoleCannotTamperWithTheAuditTrail() throws Exception {
        try (Connection rt = runtime(); Statement s = rt.createStatement()) {
            s.executeQuery("SELECT count(*) FROM audit_events").close();
            assertThatThrownBy(() -> s.execute("UPDATE audit_events SET outcome = 'SUCCESS'")).isInstanceOf(SQLException.class)
                    .hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("DELETE FROM audit_events")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("TRUNCATE audit_events")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("ALTER TABLE audit_events DISABLE TRIGGER ALL")).hasMessageContaining("must be owner");
            assertThatThrownBy(() -> s.execute("DROP TRIGGER trg_audit_events_append_only ON audit_events")).hasMessageContaining("must be owner");
            assertThatThrownBy(() -> s.execute("SET session_replication_role = replica")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("ALTER TABLE audit_events OWNER TO kshetrapal_runtime")).isInstanceOf(SQLException.class);
            assertThatThrownBy(() -> s.execute("DELETE FROM parcels")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("UPDATE assessments SET risk_score = 0")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("DROP TABLE officer_decisions")).hasMessageContaining("must be owner");
            assertThatThrownBy(() -> s.execute("CREATE TABLE intruder (i int)")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("CREATE TEMP TABLE intruder (i int)")).hasMessageContaining("permission denied");
            assertThatThrownBy(() -> s.execute("CREATE ROLE intruder")).hasMessageContaining("permission denied");
        }
    }

    private static Connection runtime() throws SQLException {
        return DriverManager.getConnection(POSTGIS.getJdbcUrl(), RUNTIME_ROLE, RUNTIME_PASSWORD);
    }

    private static String privilege(String table, String privilege) {
        return "SELECT has_table_privilege(current_user, '" + table + "', '" + privilege + "')";
    }

    private static boolean bool(Statement s, String sql) throws SQLException {
        try (ResultSet rs = s.executeQuery(sql)) {
            rs.next();
            return rs.getBoolean(1);
        }
    }
}
