package com.kshetrapal.coreapi.security;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.not;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.verifyNoInteractions;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.options;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.controller.CurrentUserController;
import com.kshetrapal.coreapi.controller.ParcelController;
import com.kshetrapal.coreapi.service.ParcelService;
import com.kshetrapal.coreapi.support.SecuredSlice;
import com.kshetrapal.coreapi.support.TestJwts;
import java.time.Instant;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.ResultActions;

/**
 * Token validation through the application's real decoder: signature against the published JWKS (RS256 only),
 * issuer, audience, expiry, not-before, subject. Every rejection is a 401 problem document that reveals
 * nothing about the token.
 */
@WebMvcTest({CurrentUserController.class, ParcelController.class})
@SecuredSlice
class TokenValidationTest {

    @DynamicPropertySource
    static void jwks(DynamicPropertyRegistry registry) {
        TestJwts.register(registry);
    }

    @Autowired
    MockMvc mvc;

    @Autowired
    AuditService audit;

    @MockitoBean
    ParcelService parcels;

    private ResultActions me(String authorization) throws Exception {
        var req = get("/api/v1/me");
        if (authorization != null) {
            req.header(HttpHeaders.AUTHORIZATION, authorization);
        }
        return mvc.perform(req);
    }

    private void assertRejected(String token) throws Exception {
        me("Bearer " + token)
                .andExpect(status().isUnauthorized())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("INVALID_TOKEN"))
                .andExpect(jsonPath("$.requestId").exists())
                .andExpect(header().string(HttpHeaders.WWW_AUTHENTICATE, containsString("invalid_token")))
                .andExpect(content().string(not(containsString(token))));
    }

    @Test
    void noTokenIs401WithBearerChallenge() throws Exception {
        me(null).andExpect(status().isUnauthorized())
                .andExpect(header().string(HttpHeaders.WWW_AUTHENTICATE, "Bearer realm=\"kshetrapal\""))
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"))
                .andExpect(jsonPath("$.status").value(401));
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isUnauthorized());
        verifyNoInteractions(parcels);
        verifyNoInteractions(audit);   // 401s are logged, not audited
    }

    @Test
    void validTokenIsAcceptedAndIdentityComesFromIt() throws Exception {
        me(TestJwts.OFFICER.bearer()).andExpect(status().isOk())
                .andExpect(jsonPath("$.subject").value(TestJwts.OFFICER.sub()))
                .andExpect(jsonPath("$.username").value("dev-officer"))
                .andExpect(jsonPath("$.roles[0]").value("LOAN_OFFICER"))
                .andExpect(jsonPath("$.tokenExpiresAt").exists())
                .andExpect(jsonPath("$.token").doesNotExist());
    }

    @Test
    void validTokenForEachRole() throws Exception {
        for (var u : new TestJwts.User[] {TestJwts.ADMIN, TestJwts.OFFICER, TestJwts.MANAGER, TestJwts.ANALYST}) {
            me(u.bearer()).andExpect(status().isOk())
                    .andExpect(jsonPath("$.subject").value(u.sub()))
                    .andExpect(jsonPath("$.roles.length()").value(1))
                    .andExpect(jsonPath("$.roles[0]").value(u.roles().getFirst()));
        }
    }

    @Test
    void expiredTokenIsRejected() throws Exception {
        assertRejected(TestJwts.builder().expired().sign());
    }

    @Test
    void tokenWithoutExpiryIsRejected() throws Exception {
        assertRejected(TestJwts.builder().noExpiry().sign());
    }

    @Test
    void tokenNotYetValidIsRejected() throws Exception {
        assertRejected(TestJwts.builder().notBefore(Instant.now().plusSeconds(600)).sign());
    }

    @Test
    void wrongIssuerIsRejected() throws Exception {
        assertRejected(TestJwts.builder().issuer("https://evil.example/realms/kshetrapal").sign());
        assertRejected(TestJwts.builder().issuer("http://localhost:8180/realms/master").sign());
        assertRejected(TestJwts.builder().issuer(TestJwts.ISSUER + "/").sign());
    }

    @Test
    void wrongOrMissingAudienceIsRejected() throws Exception {
        assertRejected(TestJwts.builder().audience("account").sign());
        assertRejected(TestJwts.builder().audience("realm-management", "kshetrapal-web").sign());
        assertRejected(TestJwts.builder().noAudience().sign());
    }

    @Test
    void audienceListContainingTheBackendIsAccepted() throws Exception {
        me("Bearer " + TestJwts.builder().audience("account", TestJwts.AUDIENCE).sign()).andExpect(status().isOk());
    }

    @Test
    void tokenWithoutSubjectIsRejected() throws Exception {
        assertRejected(TestJwts.builder().noSubject().sign());
    }

    @Test
    void tokenSignedByAnUntrustedKeyIsRejected() throws Exception {
        assertRejected(TestJwts.builder().signWithImpostorKey());
    }

    @Test
    void unsignedTokenIsRejected() throws Exception {
        assertRejected(TestJwts.builder().unsigned());
    }

    @Test
    void hmacAlgorithmConfusionIsRejected() throws Exception {
        assertRejected(TestJwts.builder().hs256());
    }

    @Test
    void tamperedPayloadIsRejected() throws Exception {
        String[] parts = TestJwts.ADMIN.token().split("\\.");
        String officerPayload = TestJwts.OFFICER.token().split("\\.")[1];
        assertRejected(parts[0] + "." + officerPayload + "." + parts[2]);
    }

    @ParameterizedTest
    @ValueSource(strings = {"not-a-jwt", "a.b.c", "eyJhbGciOiJSUzI1NiJ9..", "eyJ.eyJ.sig"})
    void malformedTokensAreRejected(String token) throws Exception {
        assertRejected(token);
    }

    @Test
    void otherSchemesAndTokenLocationsAreNotAccepted() throws Exception {
        me("Basic ZGV2LWFkbWluOnBhc3N3b3Jk").andExpect(status().isUnauthorized());
        me("Bearer").andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/me").param("access_token", TestJwts.OFFICER.token()))
                .andExpect(status().isUnauthorized());
    }

    @Test
    void identityHeadersAreIgnored() throws Exception {
        mvc.perform(get("/api/v1/me").header("X-User-Id", "admin").header("X-Roles", "ADMIN")
                        .header("X-Forwarded-User", "admin"))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, TestJwts.ANALYST.bearer())
                        .header("X-User-Id", TestJwts.ADMIN.sub()).header("X-Roles", "ADMIN"))
                .andExpect(jsonPath("$.subject").value(TestJwts.ANALYST.sub()))
                .andExpect(jsonPath("$.roles[0]").value("RISK_ANALYST"));
    }

    @Test
    void validTokenWithoutKshetrapalRoleIsAuthenticatedButForbidden() throws Exception {
        me(TestJwts.NO_ROLES.bearer()).andExpect(status().isOk()).andExpect(jsonPath("$.roles.length()").value(0));
        mvc.perform(get("/api/v1/parcels/P-1").header(HttpHeaders.AUTHORIZATION, TestJwts.NO_ROLES.bearer()))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("ACCESS_DENIED"));
        verify(parcels, never()).get(any());
    }

    @Test
    void healthAndUnknownPathsWithoutTokenAreNotExposed() throws Exception {
        mvc.perform(get("/internal/admin")).andExpect(status().isUnauthorized());
        mvc.perform(get("/internal/admin").header(HttpHeaders.AUTHORIZATION, TestJwts.ADMIN.bearer()))
                .andExpect(status().isForbidden());
        mvc.perform(get("/admin/realms/kshetrapal/users").header(HttpHeaders.AUTHORIZATION, TestJwts.ADMIN.bearer()))
                .andExpect(status().isForbidden());
    }

    @Test
    void corsAllowsOnlyConfiguredOrigins() throws Exception {
        mvc.perform(options("/api/v1/me").header(HttpHeaders.ORIGIN, "http://localhost:5173")
                        .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET")
                        .header(HttpHeaders.ACCESS_CONTROL_REQUEST_HEADERS, "authorization"))
                .andExpect(status().isOk())
                .andExpect(header().string(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN, "http://localhost:5173"))
                .andExpect(header().doesNotExist(HttpHeaders.ACCESS_CONTROL_ALLOW_CREDENTIALS));
        mvc.perform(options("/api/v1/me").header(HttpHeaders.ORIGIN, "https://evil.example")
                        .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "GET"))
                .andExpect(status().isForbidden())
                .andExpect(header().doesNotExist(HttpHeaders.ACCESS_CONTROL_ALLOW_ORIGIN));
        mvc.perform(options("/api/v1/me").header(HttpHeaders.ORIGIN, "http://localhost:5173")
                        .header(HttpHeaders.ACCESS_CONTROL_REQUEST_METHOD, "DELETE"))
                .andExpect(status().isForbidden());
    }
}
