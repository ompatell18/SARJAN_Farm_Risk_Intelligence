package com.kshetrapal.coreapi.integration;

import com.kshetrapal.coreapi.support.StubEngine;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;
import java.util.UUID;
import org.flywaydb.core.Flyway;
import org.junit.jupiter.api.BeforeEach;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.core.io.ClassPathResource;
import org.springframework.jdbc.datasource.DriverManagerDataSource;
import org.springframework.jdbc.core.simple.JdbcClient;
import org.springframework.test.context.ActiveProfiles;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.web.servlet.MockMvc;
import org.testcontainers.junit.jupiter.Testcontainers;
import org.testcontainers.postgresql.PostgreSQLContainer;
import org.testcontainers.utility.DockerImageName;

/**
 * Full application against a throwaway PostgreSQL 18 + PostGIS container (Flyway runs the real
 * migrations) and an in-process stub of the Python engine. Credentials are generated test values.
 * Tests use unique parcel ids instead of cleaning tables, because audit_events is append-only.
 * Token issuer configuration is left to subclasses: {@link IntegrationTestBase} (test key) or KeycloakIT.
 *
 * <p>Like production (Phase 9, H1): Flyway migrates with the owner account, the least-privilege script
 * {@code db/roles/least_privilege_runtime_role.sql} is applied, and the <b>application connects as
 * {@code kshetrapal_runtime}</b>. Every integration test therefore proves the API works with the restricted role.
 * {@link #jdbc} is the owner's connection, used only by tests for fixtures and verification queries.
 */
@SpringBootTest
@AutoConfigureMockMvc
@ActiveProfiles("test")
@Testcontainers(disabledWithoutDocker = true)
public abstract class PostgisTestBase {

    static final PostgreSQLContainer POSTGIS = new PostgreSQLContainer(
            DockerImageName.parse(System.getProperty("postgis.image", "postgis/postgis:18-3.6"))
                    .asCompatibleSubstituteFor("postgres"))
            .withDatabaseName("kshetrapal_test")
            .withUsername("kshetrapal_test")
            .withPassword("test-only-" + UUID.randomUUID());

    static final StubEngine ENGINE = new StubEngine();

    static final String RUNTIME_ROLE = "kshetrapal_runtime";
    static final String RUNTIME_PASSWORD = "rt-test-only-" + UUID.randomUUID();
    private static boolean runtimeRoleReady;

    @DynamicPropertySource
    static void properties(DynamicPropertyRegistry registry) {
        if (!POSTGIS.isRunning()) {
            POSTGIS.start();
        }
        prepareRuntimeRole();
        registry.add("spring.datasource.url", POSTGIS::getJdbcUrl);
        registry.add("spring.datasource.username", () -> RUNTIME_ROLE);
        registry.add("spring.datasource.password", () -> RUNTIME_PASSWORD);
        registry.add("spring.flyway.user", POSTGIS::getUsername);
        registry.add("spring.flyway.password", POSTGIS::getPassword);
        registry.add("kshetrapal.assessment-engine.base-url", ENGINE::baseUrl);
    }

    /** Migrate as the owner, then apply the role script (exactly as an operator would), once per container. */
    private static synchronized void prepareRuntimeRole() {
        if (runtimeRoleReady) {
            return;
        }
        Flyway.configure().dataSource(POSTGIS.getJdbcUrl(), POSTGIS.getUsername(), POSTGIS.getPassword())
                .locations("classpath:db/migration").load().migrate();
        try (Connection c = OWNER.getConnection(); Statement s = c.createStatement()) {
            s.execute(new ClassPathResource("db/roles/least_privilege_runtime_role.sql").getContentAsString(StandardCharsets.UTF_8));
            s.execute("ALTER ROLE " + RUNTIME_ROLE + " LOGIN PASSWORD '" + RUNTIME_PASSWORD + "'");
        } catch (SQLException e) {
            throw new IllegalStateException("could not prepare the runtime role", e);
        } catch (IOException e) {
            throw new UncheckedIOException(e);
        }
        runtimeRoleReady = true;
    }

    /** Owner (superuser) connection of the test container: fixtures and verification only, never the app. */
    static final DriverManagerDataSource OWNER = new DriverManagerDataSource() {
        @Override
        public Connection getConnection() throws SQLException {
            return java.sql.DriverManager.getConnection(POSTGIS.getJdbcUrl(), POSTGIS.getUsername(), POSTGIS.getPassword());
        }
    };

    @Autowired
    protected MockMvc mvc;

    protected final JdbcClient jdbc = JdbcClient.create(OWNER);

    @BeforeEach
    void resetEngine() {
        ENGINE.reset();
    }

    protected static String uniqueParcelId() {
        return "IT-" + UUID.randomUUID().toString().substring(0, 13);
    }

    /** A valid ~1.1 ha rectangle, shifted per call so parcels do not coincide. */
    protected static String polygon(double offset) {
        double x = 75.80 + offset;
        double y = 30.90;
        return String.format(java.util.Locale.ROOT, "POLYGON((%.4f %.4f, %.4f %.4f, %.4f %.4f, %.4f %.4f, %.4f %.4f))",
                x, y, x + 0.001, y, x + 0.001, y + 0.001, x, y + 0.001, x, y);
    }

    protected static String parcelJson(String parcelId, String wkt) {
        return """
                {"parcelId":"%s","boundaryWkt":"%s","recordedAreaHa":1.1,"stateName":"Punjab",
                 "districtName":"Ludhiana","villageName":"Synthetic Village","soilType":"ALLUVIAL"}
                """.formatted(parcelId, wkt);
    }
}
