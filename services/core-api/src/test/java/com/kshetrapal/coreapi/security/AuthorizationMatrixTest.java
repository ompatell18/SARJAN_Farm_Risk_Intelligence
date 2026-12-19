package com.kshetrapal.coreapi.security;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.anyMap;
import static org.mockito.ArgumentMatchers.anyString;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.clearInvocations;
import static org.mockito.Mockito.mockingDetails;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.audit.AuditOutcome;
import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.client.AssessmentEngineClient;
import com.kshetrapal.coreapi.controller.AssessmentController;
import com.kshetrapal.coreapi.controller.AuditEventController;
import com.kshetrapal.coreapi.controller.CurrentUserController;
import com.kshetrapal.coreapi.controller.DecisionReviewController;
import com.kshetrapal.coreapi.controller.ModelInfoController;
import com.kshetrapal.coreapi.controller.ParcelController;
import com.kshetrapal.coreapi.dto.AssessmentResponse;
import com.kshetrapal.coreapi.dto.DecisionResponse;
import com.kshetrapal.coreapi.dto.PageResponse;
import com.kshetrapal.coreapi.dto.ParcelResponse;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.service.AssessmentService;
import com.kshetrapal.coreapi.service.AuditQueryService;
import com.kshetrapal.coreapi.service.DecisionReviewService;
import com.kshetrapal.coreapi.service.DecisionService;
import com.kshetrapal.coreapi.service.ParcelService;
import com.kshetrapal.coreapi.support.Fixtures;
import com.kshetrapal.coreapi.support.SecuredSlice;
import com.kshetrapal.coreapi.support.TestJwts;
import com.kshetrapal.coreapi.support.TestJwts.User;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.stream.Stream;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.Arguments;
import org.junit.jupiter.params.provider.MethodSource;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.MockHttpServletRequestBuilder;
import tools.jackson.databind.json.JsonMapper;

/**
 * The endpoint authorization matrix (docs/06-security/04_authorization_matrix.md), checked for every
 * endpoint and every role with real signed tokens: allowed roles reach the service; other roles get an
 * audited 403 and the service is never called.
 */
@WebMvcTest({ParcelController.class, AssessmentController.class, DecisionReviewController.class,
        AuditEventController.class, ModelInfoController.class, CurrentUserController.class})
@SecuredSlice
class AuthorizationMatrixTest {

    @DynamicPropertySource
    static void jwks(DynamicPropertyRegistry registry) {
        TestJwts.register(registry);
    }

    static final String A = TestJwts.ADMIN.username();
    static final String O = TestJwts.OFFICER.username();
    static final String M = TestJwts.MANAGER.username();
    static final String R = TestJwts.ANALYST.username();
    static final UUID ID = UUID.randomUUID();

    record Endpoint(String name, MockHttpServletRequestBuilderSupplier request, int successStatus, Set<String> allowed) {
        @Override
        public String toString() {
            return name;
        }
    }

    @FunctionalInterface
    interface MockHttpServletRequestBuilderSupplier {
        MockHttpServletRequestBuilder get();
    }

    static final List<Endpoint> MATRIX = List.of(
            new Endpoint("POST /parcels", () -> post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON)
                    .content("{\"parcelId\":\"P-1\",\"boundaryWkt\":\"" + Fixtures.VALID_POLYGON + "\"}"), 201, Set.of(O, A)),
            new Endpoint("GET /parcels/{id}", () -> get("/api/v1/parcels/P-1"), 200, Set.of(O, M, R, A)),
            new Endpoint("POST /assessments", () -> post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON)
                    .content("{\"parcelId\":\"P-1\",\"loanTerms\":{\"loanAmountInr\":55000,\"loanToSofRatio\":1.1,"
                            + "\"financedCrop\":\"WHEAT\"}}"), 201, Set.of(O, A)),
            new Endpoint("GET /assessments/{id}", () -> get("/api/v1/assessments/" + ID), 200, Set.of(O, M, R, A)),
            new Endpoint("GET /assessments", () -> get("/api/v1/assessments"), 200, Set.of(O, M, R, A)),
            new Endpoint("POST /assessments/{id}/decision", () -> post("/api/v1/assessments/" + ID + "/decision")
                    .contentType(MediaType.APPLICATION_JSON).content("{\"decision\":\"APPROVE\",\"comments\":\"ok\"}"),
                    201, Set.of(O, A)),
            new Endpoint("GET /decisions", () -> get("/api/v1/decisions"), 200, Set.of(M, A)),
            new Endpoint("GET /audit-events", () -> get("/api/v1/audit-events"), 200, Set.of(A)),
            new Endpoint("GET /model-info", () -> get("/api/v1/model-info"), 200, Set.of(M, R, A)),
            new Endpoint("GET /me", () -> get("/api/v1/me"), 200, Set.of(O, M, R, A)));

    static Stream<Arguments> everyEndpointAndRole() {
        return MATRIX.stream().flatMap(e -> Stream.of(TestJwts.ADMIN, TestJwts.OFFICER, TestJwts.MANAGER, TestJwts.ANALYST)
                .map(u -> Arguments.of(e, u)));
    }

    static Stream<Endpoint> endpoints() {
        return MATRIX.stream();
    }

    @Autowired
    MockMvc mvc;

    @Autowired
    AuditService audit;

    @MockitoBean
    ParcelService parcels;

    @MockitoBean
    AssessmentService assessments;

    @MockitoBean
    DecisionService decisions;

    @MockitoBean
    DecisionReviewService decisionReview;

    @MockitoBean
    AuditQueryService auditQuery;

    @MockitoBean
    AssessmentEngineClient engine;

    @BeforeEach
    void stubServices() {
        var json = JsonMapper.builder().build();
        when(parcels.register(any())).thenReturn(parcel());
        when(parcels.get(anyString())).thenReturn(parcel());
        AssessmentResponse assessment = new AssessmentResponse(ID, UUID.randomUUID(), "P-1", "COMPLETED", null, null,
                true, true, AssessmentResponse.NOTICE, json.readTree("{}"), null, Instant.now(), json.readTree("{}"));
        when(assessments.create(any(), any())).thenReturn(new AssessmentService.CreateResult(assessment, true));
        when(assessments.get(any())).thenReturn(assessment);
        when(assessments.list(any(), anyInt(), any())).thenReturn(new PageResponse<>(List.of(), 0, 20, 0, 0));
        when(decisions.record(any(), any())).thenReturn(new DecisionResponse(UUID.randomUUID(), ID, "APPROVE", false,
                null, "ok", "sub", "dev-officer", List.of("LOAN_OFFICER"), true, Instant.now()));
        when(decisionReview.list(any(), any(), any(), any(), any(), anyInt(), any()))
                .thenReturn(new PageResponse<>(List.of(), 0, 20, 0, 0));
        when(auditQuery.list(any(), any(), any(), any(), any(), any(), any(), anyInt(), any()))
                .thenReturn(new PageResponse<>(List.of(), 0, 20, 0, 0));
        when(engine.modelInfo()).thenReturn(json.readTree("{\"model_version\":\"3.0.0-xgboost-f101f302\"}"));
        clearInvocations(audit);
    }

    private static ParcelResponse parcel() {
        return new ParcelResponse("P-1", "EPSG:4326", "MULTIPOLYGON(...)", new ParcelResponse.Centroid(75.8, 30.9),
                new BigDecimal("1.1"), null, new ParcelResponse.Location("Punjab", "Ludhiana", null), null,
                Instant.now(), Instant.now());
    }

    private int businessCalls() {
        return Stream.of(parcels, assessments, decisions, decisionReview, auditQuery, engine)
                .mapToInt(m -> mockingDetails(m).getInvocations().size()).sum();
    }

    @ParameterizedTest(name = "{0} as {1}")
    @MethodSource("everyEndpointAndRole")
    void matrixIsEnforced(Endpoint endpoint, User user) throws Exception {
        clearInvocations(parcels, assessments, decisions, decisionReview, auditQuery, engine);
        var result = mvc.perform(endpoint.request().get().header(HttpHeaders.AUTHORIZATION, user.bearer()));
        if (endpoint.allowed().contains(user.username())) {
            result.andExpect(status().is(endpoint.successStatus()));
        } else {
            result.andExpect(status().isForbidden())
                    .andExpect(jsonPath("$.code").value("ACCESS_DENIED"))
                    .andExpect(jsonPath("$.detail").value(ProblemAccessDeniedHandler.DETAIL));
            org.assertj.core.api.Assertions.assertThat(businessCalls()).as("service must not run").isZero();
            verify(audit).recordStandalone(eq(AuditEventType.ACCESS_DENIED), eq("ENDPOINT"), anyString(),
                    eq(AuditOutcome.DENIED), anyMap());
        }
    }

    @ParameterizedTest(name = "{0} without token")
    @MethodSource("endpoints")
    void everyBusinessEndpointNeedsAToken(Endpoint endpoint) throws Exception {
        mvc.perform(endpoint.request().get()).andExpect(status().isUnauthorized())
                .andExpect(jsonPath("$.code").value("UNAUTHENTICATED"));
    }

    @ParameterizedTest(name = "{0} with no Kshetrapal role")
    @MethodSource("endpoints")
    void aValidTokenWithoutRolesReachesNothingButMe(Endpoint endpoint) throws Exception {
        var result = mvc.perform(endpoint.request().get().header(HttpHeaders.AUTHORIZATION, TestJwts.NO_ROLES.bearer()));
        if (endpoint.name().equals("GET /me")) {
            result.andExpect(status().isOk());
        } else {
            result.andExpect(status().isForbidden());
        }
    }

    @org.junit.jupiter.api.Test
    void forbiddenRoleGets403EvenForAnInvalidBody() throws Exception {
        for (var u : new User[] {TestJwts.MANAGER, TestJwts.ANALYST}) {
            mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, u.bearer())
                            .contentType(MediaType.APPLICATION_JSON).content("{}"))
                    .andExpect(status().isForbidden()).andExpect(jsonPath("$.code").value("ACCESS_DENIED"));
            mvc.perform(post("/api/v1/assessments").header(HttpHeaders.AUTHORIZATION, u.bearer())
                            .contentType(MediaType.APPLICATION_JSON).content("not json"))
                    .andExpect(status().isForbidden());
            mvc.perform(post("/api/v1/assessments/" + ID + "/decision").header(HttpHeaders.AUTHORIZATION, u.bearer())
                            .contentType(MediaType.APPLICATION_JSON).content("{\"decision\":\"AUTO_APPROVE\"}"))
                    .andExpect(status().isForbidden());
        }
        mvc.perform(get("/api/v1/decisions").param("size", "abc").header(HttpHeaders.AUTHORIZATION, TestJwts.ANALYST.bearer()))
                .andExpect(status().isForbidden());
    }

    @org.junit.jupiter.api.Test
    void deniedPathIdsAreNotRecorded() throws Exception {
        mvc.perform(post("/api/v1/assessments/" + ID + "/decision").header(HttpHeaders.AUTHORIZATION, TestJwts.ANALYST.bearer())
                        .contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isForbidden());
        verify(audit).recordStandalone(eq(AuditEventType.ACCESS_DENIED), eq("ENDPOINT"),
                eq("POST /api/v1/assessments/{id}/decision"), eq(AuditOutcome.DENIED), anyMap());
    }

    @org.junit.jupiter.api.Test
    void deniedTargetIsTheRouteTemplateNotTheRawPath() throws Exception {
        mvc.perform(get("/api/v1/audit-events").header(HttpHeaders.AUTHORIZATION, TestJwts.OFFICER.bearer()))
                .andExpect(status().isForbidden());
        verify(audit).recordStandalone(eq(AuditEventType.ACCESS_DENIED), eq("ENDPOINT"), eq("GET /api/v1/audit-events"),
                eq(AuditOutcome.DENIED), anyMap());
    }
}
