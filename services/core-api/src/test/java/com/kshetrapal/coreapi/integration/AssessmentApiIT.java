package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.CoreApiApplication;
import com.kshetrapal.coreapi.dto.AssessmentResponse;
import com.kshetrapal.coreapi.service.AssessmentService;
import com.kshetrapal.coreapi.support.Fixtures;
import com.kshetrapal.coreapi.support.TestJwts;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.WebApplicationType;
import org.springframework.boot.builder.SpringApplicationBuilder;
import org.springframework.boot.test.system.CapturedOutput;
import org.springframework.boot.test.system.OutputCaptureExtension;
import org.springframework.context.ConfigurableApplicationContext;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MvcResult;
import org.springframework.test.web.servlet.ResultActions;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

@ExtendWith(OutputCaptureExtension.class)
class AssessmentApiIT extends IntegrationTestBase {

    @Autowired
    ObjectMapper mapper;

    private String registerParcel(double offset) throws Exception {
        String id = uniqueParcelId();
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(id, polygon(offset))))
                .andExpect(status().isCreated());
        return id;
    }

    private static String newAssessment(String parcelId, String amount) {
        return """
                {"parcelId":"%s","loanTerms":{"loanAmountInr":%s,"loanToSofRatio":1.1,"financedCrop":"WHEAT"}}
                """.formatted(parcelId, amount);
    }

    private ResultActions assess(String body, String idempotencyKey) throws Exception {
        var req = post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(body);
        if (idempotencyKey != null) {
            req.header("Idempotency-Key", idempotencyKey);
        }
        return mvc.perform(req);
    }

    private JsonNode json(MvcResult r) throws Exception {
        return mapper.readTree(r.getResponse().getContentAsString());
    }

    private long count(String sql, Object param) {
        return jdbc.sql(sql).param(param).query(Long.class).single();
    }

    @Test
    void completedAssessmentIsStoredWithFullEngineResponse() throws Exception {
        String parcel = registerParcel(0.10);
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));

        MvcResult r = assess(newAssessment(parcel, "55000"), null)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("COMPLETED"))
                .andExpect(jsonPath("$.risk.probability").value(0.059951))
                .andExpect(jsonPath("$.risk.score").value(6))
                .andExpect(jsonPath("$.risk.band").value("Low"))
                .andExpect(jsonPath("$.risk.modelVersion").value("3.0.0-xgboost-f101f302"))
                .andExpect(jsonPath("$.usesSyntheticData").value(true))
                .andExpect(jsonPath("$.decisionSupportOnly").value(true))
                .andExpect(jsonPath("$.disclaimers").isMap())
                .andExpect(jsonPath("$.result.explainability.reason_codes").isArray())
                .andExpect(jsonPath("$.result.explainability.top_risk_increasing_contributors").isArray())
                .andExpect(jsonPath("$.result.agricultural_indicators").exists())
                .andExpect(jsonPath("$.result.data_provenance").exists())
                .andExpect(jsonPath("$.result.model_input_validation").exists())
                .andExpect(jsonPath("$.result.storage").doesNotExist())
                .andReturn();
        UUID id = UUID.fromString(json(r).path("assessmentId").asString());

        // the engine got the registered boundary and did not cache the result itself
        JsonNode sent = mapper.readTree(ENGINE.requests().getFirst());
        assertThat(sent.path("parcel_id").asString()).isEqualTo(parcel);
        assertThat(sent.path("boundary_wkt").asString()).startsWith("MULTIPOLYGON");
        assertThat(sent.path("crs_epsg").asInt()).isEqualTo(4326);
        assertThat(sent.path("store_result").booleanValue()).isFalse();

        // the complete engine response is stored (semantically identical JSON)
        assertThat(jdbc.sql("SELECT engine_response = CAST(:fixture AS jsonb) FROM assessments WHERE assessment_id = :id")
                .param("fixture", Fixtures.engine(Fixtures.COMPLETED)).param("id", id).query(Boolean.class).single()).isTrue();
        assertThat(count("SELECT count(*) FROM audit_events WHERE event_type = 'ASSESSMENT_CREATED' AND entity_id = ?",
                id.toString())).isEqualTo(1);
        assertThat(jdbc.sql("SELECT la.status FROM loan_applications la JOIN assessments a ON a.loan_application_ref = la.id "
                + "WHERE a.assessment_id = :id").param("id", id).query(String.class).single()).isEqualTo("ASSESSED");

        mvc.perform(get("/api/v1/assessments/" + id)).andExpect(status().isOk())
                .andExpect(jsonPath("$.risk.score").value(6))
                .andExpect(jsonPath("$.parcelId").value(parcel))
                .andExpect(jsonPath("$.result.explainability.shap_values").isMap());
    }

    @Test
    void partialAssessmentIsStoredWithoutAnyScore() throws Exception {
        String parcel = registerParcel(0.11);
        ENGINE.respond(200, Fixtures.engine(Fixtures.PARTIAL_INSUFFICIENT));

        MvcResult r = assess(newAssessment(parcel, "55000"), null)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("PARTIALLY_AVAILABLE"))
                .andExpect(jsonPath("$.errorCode").value("INSUFFICIENT_INDICATOR_DATA"))
                .andExpect(jsonPath("$.risk").doesNotExist())
                .andExpect(jsonPath("$.result.risk_prediction").doesNotExist())
                .andExpect(jsonPath("$.disclaimers").isMap())
                .andReturn();
        UUID id = UUID.fromString(json(r).path("assessmentId").asString());
        assertThat(jdbc.sql("SELECT risk_score IS NULL AND risk_probability IS NULL AND risk_band IS NULL "
                + "FROM assessments WHERE assessment_id = :id").param("id", id).query(Boolean.class).single()).isTrue();
    }

    @Test
    void engineReportedFailureIsStoredAsFailed() throws Exception {
        String parcel = registerParcel(0.12);
        ENGINE.respond(422, Fixtures.engine(Fixtures.FAILED_GEOMETRY));
        assess(newAssessment(parcel, "55000"), null)
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.status").value("FAILED"))
                .andExpect(jsonPath("$.errorCode").value("INVALID_GEOMETRY"))
                .andExpect(jsonPath("$.risk").doesNotExist());
    }

    @Test
    void engineOutagesCreateNoAssessment() throws Exception {
        String parcel = registerParcel(0.13);
        long before = count("SELECT count(*) FROM assessments a JOIN parcels p ON p.id = a.parcel_ref WHERE p.parcel_id = ?", parcel);

        ENGINE.respond(500, "{\"error\":\"Internal server error\",\"status_code\":500}");
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.code").value("ENGINE_ERROR"));

        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED), 2_500);   // read timeout in tests is 1 s
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isGatewayTimeout())
                .andExpect(jsonPath("$.code").value("ENGINE_TIMEOUT"));

        ENGINE.respond(200, "{\"status\":\"completed\"}");
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isBadGateway())
                .andExpect(jsonPath("$.code").value("ENGINE_INVALID_RESPONSE"));

        ENGINE.respond(422, Fixtures.engine(Fixtures.FASTAPI_VALIDATION));
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isUnprocessableContent())
                .andExpect(jsonPath("$.code").value("ENGINE_REJECTED_REQUEST"))
                .andExpect(jsonPath("$.errors").isArray());

        assertThat(count("SELECT count(*) FROM assessments a JOIN parcels p ON p.id = a.parcel_ref WHERE p.parcel_id = ?", parcel))
                .isEqualTo(before);
        assertThat(count("SELECT count(*) FROM loan_applications la JOIN parcels p ON p.id = la.parcel_ref WHERE p.parcel_id = ?", parcel))
                .as("no orphan loan applications").isZero();
        assertThat(count("SELECT count(*) FROM audit_events WHERE event_type = 'ASSESSMENT_ENGINE_FAILURE' AND entity_id = ?", parcel))
                .isEqualTo(4);
    }

    @Test
    void unknownParcelIs404WithoutCallingEngine() throws Exception {
        assess(newAssessment("NOT-REGISTERED-1", "55000"), null).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PARCEL_NOT_FOUND"));
        assertThat(ENGINE.requests()).isEmpty();
    }

    @Test
    void idempotencyKeyPreventsDuplicates() throws Exception {
        String parcel = registerParcel(0.14);
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        String key = "idem-" + UUID.randomUUID();

        String first = json(assess(newAssessment(parcel, "55000"), key).andExpect(status().isCreated()).andReturn())
                .path("assessmentId").asString();
        String second = json(assess(newAssessment(parcel, "55000"), key).andExpect(status().isOk()).andReturn())
                .path("assessmentId").asString();
        assertThat(second).isEqualTo(first);
        assertThat(ENGINE.requests()).hasSize(1);

        assess(newAssessment(parcel, "99000"), key).andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("IDEMPOTENCY_KEY_REUSED"));
        assess(newAssessment(parcel, "55000"), "short").andExpect(status().isBadRequest());
    }

    @Test
    void reassessmentUsesStoredTermsAndDecisionsAreRecordedOnce() throws Exception {
        String parcel = registerParcel(0.15);
        ENGINE.respond(200, Fixtures.engine(Fixtures.PARTIAL_INSUFFICIENT));
        JsonNode partial = json(assess(newAssessment(parcel, "55000"), null).andExpect(status().isCreated()).andReturn());
        String applicationId = partial.path("applicationId").asString();

        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        JsonNode completed = json(assess("""
                {"parcelId":"%s","applicationId":"%s"}""".formatted(parcel, applicationId), null)
                .andExpect(status().isCreated()).andReturn());
        assertThat(completed.path("applicationId").asString()).isEqualTo(applicationId);
        JsonNode resent = mapper.readTree(ENGINE.requests().getLast());
        assertThat(resent.path("loan_terms").path("loan_amount_inr").decimalValue()).isEqualByComparingTo("55000");
        String assessmentId = completed.path("assessmentId").asString();

        // Low risk + REJECT is an override and needs a reason
        String decisionUrl = "/api/v1/assessments/" + assessmentId + "/decision";
        mvc.perform(post(decisionUrl).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"REJECT\",\"comments\":\"Title dispute\"}"))
                .andExpect(status().isUnprocessableContent())
                .andExpect(jsonPath("$.code").value("OVERRIDE_REASON_REQUIRED"));
        mvc.perform(post(decisionUrl).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"REJECT\",\"comments\":\"Title dispute\","
                                + "\"overrideReason\":\"Unresolved land title dispute found in field visit\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.override").value(true))
                .andExpect(jsonPath("$.officerId").value(TestJwts.OFFICER.sub()))
                .andExpect(jsonPath("$.officerUsername").value("dev-officer"))
                .andExpect(jsonPath("$.officerVerified").value(true));

        // one decision per assessment and per application
        mvc.perform(post(decisionUrl).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVE\",\"comments\":\"x\"}"))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("DECISION_ALREADY_RECORDED"));
        mvc.perform(post("/api/v1/assessments/" + partial.path("assessmentId").asString() + "/decision")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"REFER_FOR_REVIEW\",\"comments\":\"x\"}"))
                .andExpect(status().isConflict());

        // a decided application cannot be re-assessed
        assess("""
                {"parcelId":"%s","applicationId":"%s"}""".formatted(parcel, applicationId), null)
                .andExpect(status().isConflict());

        mvc.perform(get("/api/v1/assessments/" + assessmentId)).andExpect(status().isOk())
                .andExpect(jsonPath("$.officerDecision.decision").value("REJECT"))
                .andExpect(jsonPath("$.risk.band").value("Low"));
        assertThat(jdbc.sql("SELECT status FROM loan_applications WHERE application_id = :id")
                .param("id", UUID.fromString(applicationId)).query(String.class).single()).isEqualTo("DECISION_RECORDED");
        assertThat(count("SELECT count(*) FROM audit_events WHERE event_type = 'OFFICER_DECISION_RECORDED' AND entity_id = ?",
                assessmentId)).isEqualTo(1);
    }

    @Test
    void failedAssessmentCannotCarryADecision() throws Exception {
        String parcel = registerParcel(0.16);
        ENGINE.respond(422, Fixtures.engine(Fixtures.FAILED_GEOMETRY));
        String id = json(assess(newAssessment(parcel, "55000"), null).andReturn()).path("assessmentId").asString();
        mvc.perform(post("/api/v1/assessments/" + id + "/decision").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVE\",\"comments\":\"x\",\"overrideReason\":\"y\"}"))
                .andExpect(status().isConflict()).andExpect(jsonPath("$.code").value("ASSESSMENT_NOT_DECIDABLE"));
        mvc.perform(post("/api/v1/assessments/" + UUID.randomUUID() + "/decision").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVE\",\"comments\":\"x\"}"))
                .andExpect(status().isNotFound());
    }

    @Test
    void listSupportsPaginationAndFilters() throws Exception {
        String parcel = registerParcel(0.17);
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        for (int i = 0; i < 3; i++) {
            assess(newAssessment(parcel, "55000"), null).andExpect(status().isCreated());
        }
        ENGINE.respond(200, Fixtures.engine(Fixtures.PARTIAL_INCOMPATIBLE));
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isCreated());

        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("size", "2"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items.length()").value(2))
                .andExpect(jsonPath("$.totalElements").value(4))
                .andExpect(jsonPath("$.totalPages").value(2))
                .andExpect(jsonPath("$.items[0].status").value("PARTIALLY_AVAILABLE"));   // newest first
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("size", "2").param("page", "1"))
                .andExpect(jsonPath("$.items.length()").value(2));
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("status", "COMPLETED"))
                .andExpect(jsonPath("$.totalElements").value(3));
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("riskBand", "Low")
                        .param("modelVersion", "3.0.0-xgboost-f101f302"))
                .andExpect(jsonPath("$.totalElements").value(3))
                .andExpect(jsonPath("$.items[0].risk.score").value(6))
                .andExpect(jsonPath("$.items[0].hasOfficerDecision").value(false));
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("from", "2999-01-01T00:00:00Z"))
                .andExpect(jsonPath("$.totalElements").value(0));
        mvc.perform(get("/api/v1/assessments").param("size", "101")).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_PAGINATION"));
        mvc.perform(get("/api/v1/assessments").param("page", "-1")).andExpect(status().isBadRequest());
    }

    @Test
    void listFiltersByDecisionStatusAndSeveralStatuses() throws Exception {
        String parcel = registerParcel(0.20);
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        String decided = json(assess(newAssessment(parcel, "55000"), null).andExpect(status().isCreated()).andReturn())
                .path("assessmentId").asString();
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isCreated());
        ENGINE.respond(200, Fixtures.engine(Fixtures.PARTIAL_INSUFFICIENT));
        assess(newAssessment(parcel, "55000"), null).andExpect(status().isCreated());
        ENGINE.respond(422, Fixtures.engine(Fixtures.FAILED_GEOMETRY));
        assess(newAssessment(parcel, "55000"), null);
        mvc.perform(post("/api/v1/assessments/" + decided + "/decision").contentType(MediaType.APPLICATION_JSON)
                .content("{\"decision\":\"APPROVE\",\"comments\":\"Field visit consistent\"}"))
                .andExpect(status().isCreated());

        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel)).andExpect(jsonPath("$.totalElements").value(4));
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("hasDecision", "true"))
                .andExpect(jsonPath("$.totalElements").value(1))
                .andExpect(jsonPath("$.items[0].assessmentId").value(decided))
                .andExpect(jsonPath("$.items[0].hasOfficerDecision").value(true));
        // the officer queue: decidable (completed or partial) and not yet decided, counted exactly across pages
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("hasDecision", "false")
                        .param("status", "COMPLETED,PARTIALLY_AVAILABLE").param("size", "1"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.totalElements").value(2))
                .andExpect(jsonPath("$.items[0].hasOfficerDecision").value(false));
        mvc.perform(get("/api/v1/assessments").param("parcelId", parcel).param("status", "FAILED")
                        .param("status", "COMPLETED"))
                .andExpect(jsonPath("$.totalElements").value(3));
        mvc.perform(get("/api/v1/assessments").param("hasDecision", "maybe")).andExpect(status().isBadRequest());
        mvc.perform(get("/api/v1/assessments").param("status", "APPROVED")).andExpect(status().isBadRequest());
    }

    @Test
    void storedHistorySurvivesAnApplicationRestart() throws Exception {
        String parcel = registerParcel(0.18);
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        UUID id = UUID.fromString(json(assess(newAssessment(parcel, "55000"), null).andReturn()).path("assessmentId").asString());

        try (ConfigurableApplicationContext fresh = new SpringApplicationBuilder(CoreApiApplication.class)
                .web(WebApplicationType.NONE)
                .run("--spring.profiles.active=test",   // command-line args outrank application.yml
                        "--spring.datasource.url=" + POSTGIS.getJdbcUrl(),
                        "--spring.datasource.username=" + POSTGIS.getUsername(),
                        "--spring.datasource.password=" + POSTGIS.getPassword(),
                        // Flyway runs as the schema owner (application.yml has no fallback since Phase 9 H1
                        // hardening; the standalone test uses the same container user for both roles).
                        "--spring.flyway.user=" + POSTGIS.getUsername(),
                        "--spring.flyway.password=" + POSTGIS.getPassword(),
                        "--kshetrapal.assessment-engine.base-url=http://127.0.0.1:9",
                        "--kshetrapal.security.jwk-set-uri=" + TestJwts.jwkSetUri())) {
            AssessmentResponse reloaded = fresh.getBean(AssessmentService.class).get(id);
            assertThat(reloaded.risk().score()).isEqualTo(6);
            assertThat(reloaded.parcelId()).isEqualTo(parcel);
            assertThat(reloaded.result().path("explainability").path("reason_codes").isArray()).isTrue();
        }
    }

    @Test
    void logsContainNoLoanAmountsCoordinatesOrParcelIds(CapturedOutput output) throws Exception {
        String parcel = registerParcel(0.19);   // vertices 75.9900 30.9000, 75.9910 30.9000, ...
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        assess(newAssessment(parcel, "987654.31"), null).andExpect(status().isCreated());
        ENGINE.respond(500, "{}");
        assess(newAssessment(parcel, "987654.31"), null).andExpect(status().isBadGateway());

        String logs = output.getAll();
        assertThat(logs).contains("engine call").contains("assessment stored");
        // Sensitive values, matched in the exact shapes they would take if leaked. Each pattern is anchored on
        // non-digit boundaries so a log timestamp (e.g. 11:23:30.905Z) or a process id can never match by chance.
        assertThat(logs).doesNotContain("POLYGON", parcel, POSTGIS.getPassword());
        assertThat(logs).doesNotContainPattern("(?<![\\d.])987654(\\.31)?(?![\\d])");          // loan amount
        assertThat(logs).doesNotContainPattern("75\\.99(10|00)?\\s*,?\\s*30\\.90(10|00)?(?!\\d)"); // lon/lat pair
        assertThat(logs).doesNotContainPattern("(?<![\\d.])75\\.99(10|00)(?!\\d)");             // a vertex longitude
        assertThat(logs).doesNotContainPattern("eyJ[A-Za-z0-9_-]{8,}\\.eyJ[A-Za-z0-9_-]{8,}");      // any JWT (bearer token)
        assertThat(logs).doesNotContainIgnoringCase("authorization: bearer");
    }
}
