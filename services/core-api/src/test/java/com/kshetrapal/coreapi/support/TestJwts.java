package com.kshetrapal.coreapi.support;

import com.nimbusds.jose.JOSEObjectType;
import com.nimbusds.jose.JWSAlgorithm;
import com.nimbusds.jose.JWSHeader;
import com.nimbusds.jose.crypto.MACSigner;
import com.nimbusds.jose.crypto.RSASSASigner;
import com.nimbusds.jose.jwk.JWKSet;
import com.nimbusds.jose.jwk.RSAKey;
import com.nimbusds.jose.jwk.gen.RSAKeyGenerator;
import com.nimbusds.jwt.JWTClaimsSet;
import com.nimbusds.jwt.PlainJWT;
import com.nimbusds.jwt.SignedJWT;
import com.kshetrapal.coreapi.security.KeycloakRoleConverter;
import com.sun.net.httpserver.HttpServer;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.security.SecureRandom;
import java.time.Duration;
import java.time.Instant;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import java.util.concurrent.Executors;
import org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors;
import org.springframework.test.context.DynamicPropertyRegistry;

/**
 * Test-only token issuer. Generates a fresh RSA key per test run (nothing secret is stored in the repo),
 * publishes its public key through an in-process JWKS endpoint, and mints Keycloak-shaped access tokens,
 * valid or deliberately broken (expired, wrong issuer, wrong audience, wrong key, unsigned, HS256 ...).
 * The backend validates them through its real decoder: JWKS fetch over HTTP, RS256 check, claim validators.
 */
public final class TestJwts {

    /** Must match kshetrapal.security.issuer-uri in application-test.yml. */
    public static final String ISSUER = "https://test-issuer.kshetrapal.invalid/realms/kshetrapal";
    public static final String AUDIENCE = "kshetrapal-backend";
    public static final String KID = "test-signing-key";

    private static final RSAKey TRUSTED = generate(KID);
    /** Same key id as the trusted key, different key material: the signature must not verify. */
    private static final RSAKey IMPOSTOR = generate(KID);
    private static volatile HttpServer jwks;

    private TestJwts() {
    }

    // ── well-known test users (subjects are random per run, like Keycloak user ids) ───────────
    public static final User OFFICER = new User(UUID.randomUUID().toString(), "dev-officer", List.of("LOAN_OFFICER"));
    public static final User OFFICER_2 = new User(UUID.randomUUID().toString(), "dev-officer-2", List.of("LOAN_OFFICER"));
    public static final User MANAGER = new User(UUID.randomUUID().toString(), "dev-manager", List.of("CREDIT_MANAGER"));
    public static final User ANALYST = new User(UUID.randomUUID().toString(), "dev-analyst", List.of("RISK_ANALYST"));
    public static final User ADMIN = new User(UUID.randomUUID().toString(), "dev-admin", List.of("ADMIN"));
    public static final User NO_ROLES = new User(UUID.randomUUID().toString(), "dev-nobody", List.of("offline_access"));

    public record User(String sub, String username, List<String> roles) {
        public String token() {
            return builder().user(this).sign();
        }

        public String bearer() {
            return "Bearer " + token();
        }
    }

    public static Builder builder() {
        return new Builder();
    }

    /** spring-security-test post-processor for slice tests that do not exercise token parsing. */
    public static SecurityMockMvcRequestPostProcessors.JwtRequestPostProcessor jwtFor(User u) {
        return SecurityMockMvcRequestPostProcessors.jwt()
                .jwt(j -> j.subject(u.sub()).claim("preferred_username", u.username())
                        .claim("realm_access", Map.of("roles", u.roles())).issuer(ISSUER).audience(List.of(AUDIENCE)))
                .authorities(KeycloakRoleConverter::authorities);
    }

    /** Registers the JWKS URL of the in-process key server for the backend's decoder. */
    public static void register(DynamicPropertyRegistry registry) {
        registry.add("kshetrapal.security.jwk-set-uri", TestJwts::jwkSetUri);
        registry.add("kshetrapal.security.issuer-uri", () -> ISSUER);
        registry.add("kshetrapal.security.audience", () -> AUDIENCE);
    }

    public static synchronized String jwkSetUri() {
        if (jwks == null) {
            try {
                HttpServer server = HttpServer.create(new InetSocketAddress(InetAddress.getLoopbackAddress(), 0), 0);
                byte[] body = new JWKSet(TRUSTED.toPublicJWK()).toString().getBytes(StandardCharsets.UTF_8);
                server.createContext("/certs", ex -> {
                    ex.getResponseHeaders().add("Content-Type", "application/json");
                    ex.sendResponseHeaders(200, body.length);
                    ex.getResponseBody().write(body);
                    ex.close();
                });
                server.setExecutor(Executors.newSingleThreadExecutor(r -> {
                    Thread t = new Thread(r, "test-jwks");
                    t.setDaemon(true);
                    return t;
                }));
                server.start();
                jwks = server;
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
        }
        return "http://127.0.0.1:" + jwks.getAddress().getPort() + "/certs";
    }

    public static final class Builder {
        private String sub = OFFICER.sub();
        private String username = OFFICER.username();
        private List<String> roles = OFFICER.roles();
        private String issuer = ISSUER;
        private List<String> audience = List.of(AUDIENCE);
        private Instant issuedAt = Instant.now();
        private Instant expiresAt = Instant.now().plus(Duration.ofHours(2));
        private Instant notBefore;
        private boolean omitSubject;
        private boolean omitExpiry;

        public Builder user(User u) {
            sub = u.sub();
            username = u.username();
            roles = u.roles();
            return this;
        }

        public Builder issuer(String v) { issuer = v; return this; }
        public Builder audience(String... v) { audience = List.of(v); return this; }
        public Builder noAudience() { audience = List.of(); return this; }
        public Builder expired() {
            issuedAt = Instant.now().minus(Duration.ofHours(1));
            expiresAt = Instant.now().minus(Duration.ofMinutes(10));   // well beyond the 30 s clock skew
            return this;
        }
        public Builder notBefore(Instant v) { notBefore = v; return this; }
        public Builder noSubject() { omitSubject = true; return this; }
        public Builder noExpiry() { omitExpiry = true; return this; }

        JWTClaimsSet claims() {
            JWTClaimsSet.Builder b = new JWTClaimsSet.Builder()
                    .issuer(issuer)
                    .issueTime(Date.from(issuedAt))
                    .jwtID(UUID.randomUUID().toString())
                    .claim("typ", "Bearer")
                    .claim("azp", "kshetrapal-dev-cli")
                    .claim("preferred_username", username)
                    .claim("realm_access", Map.of("roles", new ArrayList<>(roles)));
            if (!omitSubject) b.subject(sub);
            if (!omitExpiry) b.expirationTime(Date.from(expiresAt));
            if (!audience.isEmpty()) b.audience(audience);
            if (notBefore != null) b.notBeforeTime(Date.from(notBefore));
            return b.build();
        }

        /** RS256 with the trusted key (the only way to get a valid token). */
        public String sign() {
            return rs256(TRUSTED);
        }

        /** RS256 with a different key that claims the trusted key id. */
        public String signWithImpostorKey() {
            return rs256(IMPOSTOR);
        }

        /** alg=none, no signature. */
        public String unsigned() {
            return new PlainJWT(claims()).serialize();
        }

        /** HS256 keyed with the public key bytes: the classic algorithm-confusion attack. */
        public String hs256() {
            try {
                byte[] secret = TRUSTED.toRSAPublicKey().getEncoded();
                SignedJWT jwt = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.HS256).keyID(KID).build(), claims());
                jwt.sign(new MACSigner(secret));
                return jwt.serialize();
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
        }

        private String rs256(RSAKey key) {
            try {
                SignedJWT jwt = new SignedJWT(new JWSHeader.Builder(JWSAlgorithm.RS256).keyID(key.getKeyID())
                        .type(JOSEObjectType.JWT).build(), claims());
                jwt.sign(new RSASSASigner(key));
                return jwt.serialize();
            } catch (Exception e) {
                throw new IllegalStateException(e);
            }
        }
    }

    private static RSAKey generate(String kid) {
        try {
            return new RSAKeyGenerator(2048).keyID(kid).secureRandom(new SecureRandom()).generate();
        } catch (Exception e) {
            throw new IllegalStateException(e);
        }
    }
}
