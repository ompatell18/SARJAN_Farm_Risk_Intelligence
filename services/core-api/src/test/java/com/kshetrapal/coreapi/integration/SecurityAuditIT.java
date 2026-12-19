package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.support.Fixtures;
import com.kshetrapal.coreapi.support.TestJwts;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MvcResult;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/** Officer identity, audit identity and the role-restricted endpoints against the real database. */
class SecurityAuditIT extends IntegrationTestBase {

    @Autowired
    ObjectMapper mapper;

    private String registerParcel(double offset) throws Exception {
        String id = uniqueParcelId();
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(id, polygon(offset))))
                .andExpect(status().isCreated());
        return id;
    }

    private String completedAssessment(double offset) throws Exception {
        String parcel = registerParcel(offset);
        ENGINE.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        MvcResult r = mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content("""
                        {"parcelId":"%s","loanTerms":{"loanAmountInr":55000,"loanToSofRatio":1.1,"financedCrop":"WHEAT"}}
                        """.formatted(parcel)))
                .andExpect(status().isCreated()).andReturn();
        return json(r).path("assessmentId").asString();
    }

    private JsonNode json(MvcResult r) throws Exception {
        return mapper.readTree(r.getResponse().getContentAsString());
    }

    private Map<String, Object> row(String sql, Object param) {
        return jdbc.sql(sql).param(param).query().singleRow();
    }

    private long count(String sql, Object... params) {
        var spec = jdbc.sql(sql);
        for (Object p : params) {
            spec = spec.param(p);
        }
        return spec.query(Long.class).single();
    }

    @Test
    void decisionIsAttributedToTheTokenSubjectAndSpoofingIsRefused() throws Exception {
        String assessmentId = completedAssessment(0.30);
        String url = "/api/v1/assessments/" + assessmentId + "/decision";

        // spoof: officer claims to be someone else
        mvc.perform(post(url).contentType(MediaType.APPLICATION_JSON).content("""
                        {"officerId":"%s","decision":"APPROVE","comments":"Looks fine"}""".formatted(TestJwts.OFFICER_2.sub())))
                .andExpect(status().isForbidden())
                .andExpect(jsonPath("$.code").value("OFFICER_IDENTITY_MISMATCH"));
        assertThat(count("SELECT count(*) FROM officer_decisions d JOIN assessments a ON a.id = d.assessment_ref "
                + "WHERE a.assessment_id = ?::uuid", assessmentId)).isZero();
        Map<String, Object> denied = row("""
                SELECT actor_id, actor_verified, actor_roles, outcome, details::text AS details FROM audit_events
                WHERE event_type = 'ACCESS_DENIED' AND entity_type = 'ASSESSMENT' AND entity_id = ?""", assessmentId);
        assertThat(denied).containsEntry("actor_id", TestJwts.OFFICER.sub()).containsEntry("actor_verified", true)
                .containsEntry("actor_roles", "LOAN_OFFICER").containsEntry("outcome", "DENIED");
        assertThat((String) denied.get("details")).contains("OFFICER_IDENTITY_MISMATCH", TestJwts.OFFICER_2.sub());

        // naming yourself (username) is tolerated, but identity still comes from the token
        mvc.perform(post(url).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"officerId\":\"dev-officer\",\"decision\":\"APPROVE\",\"comments\":\"Looks fine\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.officerId").value(TestJwts.OFFICER.sub()))
                .andExpect(jsonPath("$.officerUsername").value("dev-officer"))
                .andExpect(jsonPath("$.officerRoles[0]").value("LOAN_OFFICER"))
                .andExpect(jsonPath("$.officerVerified").value(true));
        Map<String, Object> stored = row("""
                SELECT d.officer_id, d.officer_username, d.officer_roles, d.officer_verified FROM officer_decisions d
                JOIN assessments a ON a.id = d.assessment_ref WHERE a.assessment_id = ?::uuid""", assessmentId);
        assertThat(stored).containsEntry("officer_id", TestJwts.OFFICER.sub())
                .containsEntry("officer_username", "dev-officer")
                .containsEntry("officer_roles", "LOAN_OFFICER")
                .containsEntry("officer_verified", true);

        Map<String, Object> recorded = row("""
                SELECT actor_id, actor_roles, outcome, details::text AS details FROM audit_events
                WHERE event_type = 'OFFICER_DECISION_RECORDED' AND entity_id = ?""", assessmentId);
        assertThat(recorded).containsEntry("actor_id", TestJwts.OFFICER.sub()).containsEntry("outcome", "SUCCESS");
        assertThat((String) recorded.get("details")).doesNotContain("officerIdClaimed");
    }

    @Test
    void decisionWithoutOfficerIdUsesTheCallerAndAdminRoleIsRecorded() throws Exception {
        String assessmentId = completedAssessment(0.31);
        mvc.perform(post("/api/v1/assessments/" + assessmentId + "/decision")
                        .header(HttpHeaders.AUTHORIZATION, TestJwts.ADMIN.bearer())
                        .contentType(MediaType.APPLICATION_JSON).content("{\"decision\":\"REFER_FOR_REVIEW\",\"comments\":\"x\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.officerId").value(TestJwts.ADMIN.sub()))
                .andExpect(jsonPath("$.officerRoles[0]").value("ADMIN"));
    }

    @Test
    void otherRolesCannotRecordDecisions() throws Exception {
        String assessmentId = completedAssessment(0.32);
        for (var u : new TestJwts.User[] {TestJwts.MANAGER, TestJwts.ANALYST}) {
            mvc.perform(post("/api/v1/assessments/" + assessmentId + "/decision")
                            .header(HttpHeaders.AUTHORIZATION, u.bearer())
                            .contentType(MediaType.APPLICATION_JSON).content("{\"decision\":\"APPROVE\",\"comments\":\"x\"}"))
                    .andExpect(status().isForbidden());
        }
        assertThat(count("SELECT count(*) FROM officer_decisions d JOIN assessments a ON a.id = d.assessment_ref "
                + "WHERE a.assessment_id = ?::uuid", assessmentId)).isZero();
    }

    @Test
    void auditRecordsTheAuthenticatedActorRoleOutcomeAndRequestId() throws Exception {
        String parcel = uniqueParcelId();
        MvcResult r = mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON)
                        .header("X-Request-Id", "req-audit-identity-1").content(parcelJson(parcel, polygon(0.33))))
                .andExpect(status().isCreated()).andReturn();
        assertThat(r.getResponse().getHeader("X-Request-Id")).isEqualTo("req-audit-identity-1");
        Map<String, Object> e = row("""
                SELECT actor_id, actor_verified, actor_roles, outcome, request_id, occurred_at FROM audit_events
                WHERE event_type = 'PARCEL_REGISTERED' AND entity_id = ?""", parcel);
        assertThat(e).containsEntry("actor_id", TestJwts.OFFICER.sub()).containsEntry("actor_verified", true)
                .containsEntry("actor_roles", "LOAN_OFFICER").containsEntry("outcome", "SUCCESS")
                .containsEntry("request_id", "req-audit-identity-1");
        assertThat(e.get("occurred_at")).isNotNull();

        // a forbidden attempt is audited with the real caller
        String other = uniqueParcelId();
        mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, TestJwts.ANALYST.bearer())
                        .contentType(MediaType.APPLICATION_JSON).content(parcelJson(other, polygon(0.34))))
                .andExpect(status().isForbidden());
        assertThat(count("SELECT count(*) FROM parcels WHERE parcel_id = ?", other)).isZero();
        assertThat(count("""
                SELECT count(*) FROM audit_events WHERE event_type = 'ACCESS_DENIED' AND entity_type = 'ENDPOINT'
                AND entity_id = 'POST /api/v1/parcels' AND actor_id = ? AND actor_roles = 'RISK_ANALYST'
                AND outcome = 'DENIED' AND actor_verified""", TestJwts.ANALYST.sub())).isGreaterThanOrEqualTo(1);
    }

    @Test
    void unauthenticatedAndInvalidRequestsWriteNoAuditRows() throws Exception {
        long before = count("SELECT count(*) FROM audit_events");
        mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, "Bearer " + TestJwts.builder().expired().sign())
                        .contentType(MediaType.APPLICATION_JSON).content(parcelJson(uniqueParcelId(), polygon(0.35))))
                .andExpect(status().isUnauthorized());
        mvc.perform(get("/api/v1/audit-events").header(HttpHeaders.AUTHORIZATION, "Bearer garbage"))
                .andExpect(status().isUnauthorized());
        assertThat(count("SELECT count(*) FROM audit_events")).isEqualTo(before);
    }

    @Test
    void auditTrailStoresNoTokensOrSecrets() throws Exception {
        completedAssessment(0.36);
        assertThat(count("""
                SELECT count(*) FROM audit_events WHERE details::text LIKE '%eyJ%' OR details::text ILIKE '%bearer%'
                OR details::text ILIKE '%password%' OR actor_id LIKE 'eyJ%'""")).isZero();
    }

    @Test
    void onlyAdminsReadTheAuditTrailAndLegacyRowsAreShownAsStored() throws Exception {
        String legacyEntity = "LEGACY-" + uniqueParcelId();
        jdbc.sql("""
                INSERT INTO audit_events (event_id, event_type, entity_type, entity_id, actor_id, actor_verified, details)
                VALUES (gen_random_uuid(), 'PARCEL_REGISTERED', 'PARCEL', :e, 'unauthenticated', FALSE, '{}'::jsonb)
                """).param("e", legacyEntity).update();

        mvc.perform(get("/api/v1/audit-events").param("entityId", legacyEntity)
                        .header(HttpHeaders.AUTHORIZATION, TestJwts.ADMIN.bearer()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.totalElements").value(1))
                .andExpect(jsonPath("$.items[0].actorId").value("unauthenticated"))
                .andExpect(jsonPath("$.items[0].actorVerified").value(false))
                .andExpect(jsonPath("$.items[0].actorRoles.length()").value(0))
                .andExpect(jsonPath("$.items[0].outcome").doesNotExist());

        mvc.perform(get("/api/v1/audit-events").param("actorId", TestJwts.OFFICER.sub()).param("eventType", "PARCEL_REGISTERED")
                        .header(HttpHeaders.AUTHORIZATION, TestJwts.ADMIN.bearer()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.items[0].actorRoles[0]").value("LOAN_OFFICER"))
                .andExpect(jsonPath("$.items[0].outcome").value("SUCCESS"));

        for (var u : new TestJwts.User[] {TestJwts.OFFICER, TestJwts.MANAGER, TestJwts.ANALYST}) {
            mvc.perform(get("/api/v1/audit-events").header(HttpHeaders.AUTHORIZATION, u.bearer()))
                    .andExpect(status().isForbidden());
        }
        mvc.perform(get("/api/v1/audit-events").param("size", "101").header(HttpHeaders.AUTHORIZATION, TestJwts.ADMIN.bearer()))
                .andExpect(status().isBadRequest()).andExpect(jsonPath("$.code").value("INVALID_PAGINATION"));
    }

    @Test
    void creditManagersReviewDecisionsByOfficer() throws Exception {
        String assessmentId = completedAssessment(0.37);
        mvc.perform(post("/api/v1/assessments/" + assessmentId + "/decision")
                        .header(HttpHeaders.AUTHORIZATION, TestJwts.OFFICER_2.bearer())
                        .contentType(MediaType.APPLICATION_JSON).content("{\"decision\":\"APPROVE\",\"comments\":\"ok\"}"))
                .andExpect(status().isCreated());

        mvc.perform(get("/api/v1/decisions").param("officerId", TestJwts.OFFICER_2.sub())
                        .header(HttpHeaders.AUTHORIZATION, TestJwts.MANAGER.bearer()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.totalElements").value(1))
                .andExpect(jsonPath("$.items[0].assessmentId").value(assessmentId))
                .andExpect(jsonPath("$.items[0].officerUsername").value("dev-officer-2"));
        mvc.perform(get("/api/v1/decisions").header(HttpHeaders.AUTHORIZATION, TestJwts.OFFICER.bearer()))
                .andExpect(status().isForbidden());
        mvc.perform(get("/api/v1/decisions").header(HttpHeaders.AUTHORIZATION, TestJwts.ANALYST.bearer()))
                .andExpect(status().isForbidden());
    }

    @Test
    void modelInfoIsPassedThroughForAnalystsOnly() throws Exception {
        mvc.perform(get("/api/v1/model-info").header(HttpHeaders.AUTHORIZATION, TestJwts.ANALYST.bearer()))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.model_version").value("3.0.0-xgboost-f101f302"))
                .andExpect(jsonPath("$.synthetic_data_warning").exists());
        mvc.perform(get("/api/v1/model-info").header(HttpHeaders.AUTHORIZATION, TestJwts.OFFICER.bearer()))
                .andExpect(status().isForbidden());
    }

    @Test
    void healthIsPublicAndRevealsNothing() throws Exception {
        mvc.perform(get("/actuator/health").header(HttpHeaders.AUTHORIZATION, ""))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("UP"))
                .andExpect(jsonPath("$.components").doesNotExist())
                .andExpect(jsonPath("$.details").doesNotExist());
        mvc.perform(get("/actuator/env")).andExpect(status().is4xxClientError());
    }
}
