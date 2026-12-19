package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse;
import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Duration;
import java.util.Base64;
import java.util.HexFormat;
import java.util.Map;
import java.util.stream.Collectors;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.testcontainers.containers.GenericContainer;
import org.testcontainers.containers.wait.strategy.Wait;
import org.testcontainers.utility.DockerImageName;
import org.testcontainers.utility.MountableFile;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * End to end against a real Keycloak (same image as docker-compose) importing the repository's realm file
 * (infra/keycloak/import/kshetrapal-realm.json) with random passwords: tokens obtained from Keycloak are validated
 * by the Core API through Keycloak's published keys, issuer and audience.
 */
class KeycloakIT extends PostgisTestBase {

    private static final String REALM_FILE = "../../infra/keycloak/import/kshetrapal-realm.json";
    private static final Map<String, String> PASSWORDS = Map.of(
            "dev-admin", random(), "dev-officer", random(), "dev-manager", random(), "dev-analyst", random());
    private static final String BOOTSTRAP_ADMIN_PASSWORD = random();

    @SuppressWarnings("resource")
    static final GenericContainer<?> KEYCLOAK = new GenericContainer<>(
            DockerImageName.parse(System.getProperty("keycloak.image", "quay.io/keycloak/keycloak:26.4")))
            .withCommand("start-dev", "--import-realm")
            .withEnv("KC_BOOTSTRAP_ADMIN_USERNAME", "kc-bootstrap-admin")
            .withEnv("KC_BOOTSTRAP_ADMIN_PASSWORD", BOOTSTRAP_ADMIN_PASSWORD)
            .withEnv("KSHETRAPAL_KC_BACKEND_CLIENT_SECRET", random())
            .withEnv("KSHETRAPAL_DEV_ADMIN_PASSWORD", PASSWORDS.get("dev-admin"))
            .withEnv("KSHETRAPAL_DEV_OFFICER_PASSWORD", PASSWORDS.get("dev-officer"))
            .withEnv("KSHETRAPAL_DEV_MANAGER_PASSWORD", PASSWORDS.get("dev-manager"))
            .withEnv("KSHETRAPAL_DEV_ANALYST_PASSWORD", PASSWORDS.get("dev-analyst"))
            .withCopyFileToContainer(MountableFile.forHostPath(Path.of(REALM_FILE)),
                    "/opt/keycloak/data/import/kshetrapal-realm.json")
            .withExposedPorts(8080)
            .waitingFor(Wait.forHttp("/realms/kshetrapal/.well-known/openid-configuration").forPort(8080)
                    .withStartupTimeout(Duration.ofMinutes(4)));

    private static final HttpClient HTTP = HttpClient.newBuilder().version(HttpClient.Version.HTTP_1_1)
            .connectTimeout(Duration.ofSeconds(5)).build();

    @DynamicPropertySource
    static void keycloak(DynamicPropertyRegistry registry) {
        if (!KEYCLOAK.isRunning()) {
            KEYCLOAK.start();
        }
        registry.add("kshetrapal.security.issuer-uri", KeycloakIT::issuer);
        registry.add("kshetrapal.security.jwk-set-uri", () -> issuer() + "/protocol/openid-connect/certs");
        registry.add("kshetrapal.security.audience", () -> "kshetrapal-backend");
    }

    @Autowired
    ObjectMapper mapper;

    private static String base() {
        return "http://" + KEYCLOAK.getHost() + ":" + KEYCLOAK.getMappedPort(8080);
    }

    private static String issuer() {
        return base() + "/realms/kshetrapal";
    }

    private static String random() {
        byte[] b = new byte[12];
        new SecureRandom().nextBytes(b);
        return "it-" + HexFormat.of().formatHex(b);
    }

    private static HttpResponse<String> tokenRequest(String realm, Map<String, String> form) throws Exception {
        String body = form.entrySet().stream()
                .map(e -> URLEncoder.encode(e.getKey(), StandardCharsets.UTF_8) + "=" + URLEncoder.encode(e.getValue(), StandardCharsets.UTF_8))
                .collect(Collectors.joining("&"));
        return HTTP.send(HttpRequest.newBuilder(URI.create(base() + "/realms/" + realm + "/protocol/openid-connect/token"))
                .header("Content-Type", "application/x-www-form-urlencoded")
                .POST(HttpRequest.BodyPublishers.ofString(body)).build(), HttpResponse.BodyHandlers.ofString());
    }

    private String token(String username) throws Exception {
        return token("kshetrapal", "kshetrapal-dev-cli", username, PASSWORDS.get(username));
    }

    private String token(String realm, String client, String username, String password) throws Exception {
        HttpResponse<String> r = tokenRequest(realm, Map.of("grant_type", "password", "client_id", client,
                "username", username, "password", password));
        assertThat(r.statusCode()).as("token request for %s via %s", username, client).isEqualTo(200);
        return mapper.readTree(r.body()).path("access_token").asString();
    }

    private JsonNode claims(String jwt) {
        return mapper.readTree(Base64.getUrlDecoder().decode(jwt.split("\\.")[1]));
    }

    @Test
    void keycloakTokensAreAcceptedAndIdentityIsTheSubject() throws Exception {
        Map<String, String> roles = Map.of("dev-admin", "ADMIN", "dev-officer", "LOAN_OFFICER",
                "dev-manager", "CREDIT_MANAGER", "dev-analyst", "RISK_ANALYST");
        for (var e : roles.entrySet()) {
            String jwt = token(e.getKey());
            JsonNode c = claims(jwt);
            assertThat(c.path("iss").asString()).isEqualTo(issuer());
            assertThat(c.path("aud").toString()).contains("kshetrapal-backend");
            mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, "Bearer " + jwt))
                    .andExpect(status().isOk())
                    .andExpect(jsonPath("$.subject").value(c.path("sub").asString()))
                    .andExpect(jsonPath("$.username").value(e.getKey()))
                    .andExpect(jsonPath("$.roles.length()").value(1))
                    .andExpect(jsonPath("$.roles[0]").value(e.getValue()));
        }
    }

    @Test
    void rolesFromKeycloakDriveAuthorizationAndAudit() throws Exception {
        String officer = token("dev-officer");
        String analyst = token("dev-analyst");
        String parcel = uniqueParcelId();

        mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, "Bearer " + officer)
                        .contentType(MediaType.APPLICATION_JSON).content(parcelJson(parcel, polygon(0.40))))
                .andExpect(status().isCreated());
        assertThat(jdbc.sql("SELECT actor_id FROM audit_events WHERE event_type = 'PARCEL_REGISTERED' AND entity_id = ?")
                .param(parcel).query(String.class).single()).isEqualTo(claims(officer).path("sub").asString());

        mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, "Bearer " + analyst)
                        .contentType(MediaType.APPLICATION_JSON).content(parcelJson(uniqueParcelId(), polygon(0.41))))
                .andExpect(status().isForbidden());
        mvc.perform(get("/api/v1/parcels/" + parcel).header(HttpHeaders.AUTHORIZATION, "Bearer " + analyst))
                .andExpect(status().isOk());
        mvc.perform(get("/api/v1/decisions").header(HttpHeaders.AUTHORIZATION, "Bearer " + token("dev-manager")))
                .andExpect(status().isOk());
        mvc.perform(get("/api/v1/audit-events").header(HttpHeaders.AUTHORIZATION, "Bearer " + analyst))
                .andExpect(status().isForbidden());
        mvc.perform(get("/api/v1/audit-events").header(HttpHeaders.AUTHORIZATION, "Bearer " + token("dev-admin")))
                .andExpect(status().isOk());
    }

    @Test
    void tokensNotIssuedForThisApiAreRejected() throws Exception {
        // same realm, a client without the kshetrapal-backend audience mapper
        HttpResponse<String> adminCli = tokenRequest("kshetrapal", Map.of("grant_type", "password", "client_id", "admin-cli",
                "username", "dev-officer", "password", PASSWORDS.get("dev-officer")));
        if (adminCli.statusCode() == 200) {
            String jwt = mapper.readTree(adminCli.body()).path("access_token").asString();
            assertThat(claims(jwt).path("aud").toString()).doesNotContain("kshetrapal-backend");
            mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, "Bearer " + jwt))
                    .andExpect(status().isUnauthorized()).andExpect(jsonPath("$.code").value("INVALID_TOKEN"));
        }
        // a different realm (other issuer, other keys)
        String master = token("master", "admin-cli", "kc-bootstrap-admin", BOOTSTRAP_ADMIN_PASSWORD);
        mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, "Bearer " + master))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void realmRefusesBadCredentialsAndConfidentialClientPasswordGrant() throws Exception {
        assertThat(tokenRequest("kshetrapal", Map.of("grant_type", "password", "client_id", "kshetrapal-dev-cli",
                "username", "dev-officer", "password", "wrong-password-123")).statusCode()).isEqualTo(401);
        assertThat(tokenRequest("kshetrapal", Map.of("grant_type", "password", "client_id", "kshetrapal-backend",
                "username", "dev-officer", "password", PASSWORDS.get("dev-officer"))).statusCode()).isIn(400, 401);
        assertThat(tokenRequest("kshetrapal", Map.of("grant_type", "password", "client_id", "kshetrapal-web",
                "username", "dev-officer", "password", PASSWORDS.get("dev-officer"))).statusCode())
                .as("browser client has no password grant").isIn(400, 401);
        HttpResponse<String> registration = HTTP.send(HttpRequest.newBuilder(URI.create(base()
                        + "/realms/kshetrapal/protocol/openid-connect/registrations?client_id=kshetrapal-web&response_type=code"))
                .GET().build(), HttpResponse.BodyHandlers.ofString());
        assertThat(registration.body()).containsIgnoringCase("registration not allowed");
    }
}
