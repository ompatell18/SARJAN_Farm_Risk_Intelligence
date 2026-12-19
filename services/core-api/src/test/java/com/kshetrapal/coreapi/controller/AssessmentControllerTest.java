package com.kshetrapal.coreapi.controller;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.hasItem;
import static org.hamcrest.Matchers.not;
import static org.hamcrest.Matchers.notNullValue;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyInt;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.ArgumentMatchers.isNull;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.dto.AssessmentResponse;
import com.kshetrapal.coreapi.dto.DecisionResponse;
import com.kshetrapal.coreapi.dto.RiskSummary;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.service.AssessmentService;
import com.kshetrapal.coreapi.service.DecisionService;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import java.util.UUID;
import com.kshetrapal.coreapi.support.DefaultAuth;
import com.kshetrapal.coreapi.support.SecuredSlice;
import org.junit.jupiter.api.Test;
import org.springframework.context.annotation.Import;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import tools.jackson.databind.json.JsonMapper;

@WebMvcTest(AssessmentController.class)
@SecuredSlice
@Import(DefaultAuth.Officer.class)
class AssessmentControllerTest {

    @Autowired
    MockMvc mvc;

    @MockitoBean
    AssessmentService assessments;

    @MockitoBean
    DecisionService decisions;

    static final String VALID = """
            {"parcelId":"SYN-PB-LDH-000001","loanTerms":{"loanAmountInr":55000,"loanToSofRatio":1.1,"financedCrop":"WHEAT"}}
            """;

    static AssessmentResponse response(boolean completed) {
        return new AssessmentResponse(UUID.randomUUID(), UUID.randomUUID(), "SYN-PB-LDH-000001",
                completed ? "COMPLETED" : "PARTIALLY_AVAILABLE", completed ? null : "INSUFFICIENT_INDICATOR_DATA",
                completed ? new RiskSummary(new BigDecimal("0.059951"), 6, "Low", "3.0.0-xgboost-f101f302") : null,
                true, true, AssessmentResponse.NOTICE,
                JsonMapper.builder().build().readTree("{\"synthetic_data\":\"synthetic\"}"), null, Instant.now(),
                JsonMapper.builder().build().readTree("{\"status\":\"completed\"}"));
    }

    @Test
    void createReturns201WithLocationAndDecisionSupportNotice() throws Exception {
        when(assessments.create(any(), isNull())).thenReturn(new AssessmentService.CreateResult(response(true), true));
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(VALID))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", containsString("/api/v1/assessments/")))
                .andExpect(header().exists("X-Request-Id"))
                .andExpect(jsonPath("$.risk.score").value(6))
                .andExpect(jsonPath("$.decisionSupportOnly").value(true))
                .andExpect(jsonPath("$.disclaimers.synthetic_data").exists());
    }

    @Test
    void partialAssessmentHasNullRisk() throws Exception {
        when(assessments.create(any(), any())).thenReturn(new AssessmentService.CreateResult(response(false), true));
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(VALID))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.risk").doesNotExist())
                .andExpect(jsonPath("$.errorCode").value("INSUFFICIENT_INDICATOR_DATA"));
    }

    @Test
    void idempotentReplayReturns200() throws Exception {
        when(assessments.create(any(), eq("key-12345678"))).thenReturn(new AssessmentService.CreateResult(response(true), false));
        mvc.perform(post("/api/v1/assessments").header("Idempotency-Key", "key-12345678")
                        .contentType(MediaType.APPLICATION_JSON).content(VALID))
                .andExpect(status().isOk());
    }

    @Test
    void missingFieldsAreRejectedBeforeCallingTheService() throws Exception {
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content("{}"))
                .andExpect(status().isBadRequest())
                .andExpect(content().contentTypeCompatibleWith(MediaType.APPLICATION_PROBLEM_JSON))
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"))
                .andExpect(jsonPath("$.requestId").value(notNullValue()))
                .andExpect(jsonPath("$.errors", hasItem(containsString("parcelId"))));
        verify(assessments, never()).create(any(), any());
    }

    @Test
    void bothLoanTermsAndApplicationIdIsRejected() throws Exception {
        String body = """
                {"parcelId":"P-1","applicationId":"%s","loanTerms":{"loanAmountInr":1,"loanToSofRatio":1}}
                """.formatted(UUID.randomUUID());
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.errors", hasItem(containsString("exactly one"))));
    }

    @Test
    void invalidLoanTermsAreRejected() throws Exception {
        String[] bodies = {
                "{\"parcelId\":\"P-1\",\"loanTerms\":{\"loanAmountInr\":55000}}",                         // no ratio or SOF
                "{\"parcelId\":\"P-1\",\"loanTerms\":{\"loanAmountInr\":-5,\"loanToSofRatio\":1}}",        // negative
                "{\"parcelId\":\"P-1\",\"loanTerms\":{\"loanAmountInr\":5,\"loanToSofRatio\":9}}",         // ratio > 5
                "{\"parcelId\":\"P-1\",\"loanTerms\":{\"loanAmountInr\":5,\"loanToSofRatio\":1,\"financedCrop\":\"FALLOW\"}}",
                "{\"parcelId\":\"P-1\",\"loanTerms\":{\"loanAmountInr\":5,\"loanToSofRatio\":1,\"financedSeason\":\"SUMMER\"}}",
                "{\"parcelId\":\"P 1; drop table\",\"loanTerms\":{\"loanAmountInr\":5,\"loanToSofRatio\":1}}"
        };
        for (String body : bodies) {
            mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(body))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        }
        verify(assessments, never()).create(any(), any());
    }

    @Test
    void malformedJsonAndWrongMediaTypeAreControlled() throws Exception {
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content("{\"parcelId\":"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("MALFORMED_REQUEST"))
                .andExpect(content().string(not(containsString("Exception"))));
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.TEXT_PLAIN).content("x"))
                .andExpect(status().isUnsupportedMediaType());
    }

    @Test
    void engineUnavailableIs503WithoutInternals() throws Exception {
        when(assessments.create(any(), any())).thenThrow(AssessmentServiceErrors.unavailable());
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(VALID))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("ENGINE_UNAVAILABLE"))
                .andExpect(content().string(not(containsString("localhost"))))
                .andExpect(content().string(not(containsString("Exception"))));
    }

    @Test
    void unexpectedErrorIs500WithoutStackTrace() throws Exception {
        when(assessments.create(any(), any())).thenThrow(new IllegalStateException("SELECT * FROM secret_table"));
        mvc.perform(post("/api/v1/assessments").contentType(MediaType.APPLICATION_JSON).content(VALID))
                .andExpect(status().isInternalServerError())
                .andExpect(jsonPath("$.code").value("INTERNAL_ERROR"))
                .andExpect(content().string(not(containsString("secret_table"))))
                .andExpect(content().string(not(containsString("at com.kshetrapal"))));
    }

    @Test
    void getWithMalformedIdIs400AndUnknownIs404() throws Exception {
        mvc.perform(get("/api/v1/assessments/not-a-uuid")).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_PARAMETER"));
        UUID id = UUID.randomUUID();
        when(assessments.get(id)).thenThrow(ApiException.notFound("ASSESSMENT_NOT_FOUND", "Assessment not found"));
        mvc.perform(get("/api/v1/assessments/" + id)).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("ASSESSMENT_NOT_FOUND"));
    }

    @Test
    void listValidatesFilters() throws Exception {
        mvc.perform(get("/api/v1/assessments").param("status", "APPROVED")).andExpect(status().isBadRequest());
        mvc.perform(get("/api/v1/assessments").param("riskBand", "Extreme")).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        mvc.perform(get("/api/v1/assessments").param("from", "yesterday")).andExpect(status().isBadRequest());
        when(assessments.list(any(), anyInt(), eq(500))).thenThrow(new ApiException(HttpStatus.BAD_REQUEST,
                "INVALID_PAGINATION", "size must be between 1 and 100"));
        mvc.perform(get("/api/v1/assessments").param("size", "500")).andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.code").value("INVALID_PAGINATION"));
    }

    @Test
    void decisionIsValidatedAndRecorded() throws Exception {
        UUID id = UUID.randomUUID();
        mvc.perform(post("/api/v1/assessments/" + id + "/decision").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"AUTO_APPROVE\",\"comments\":\"x\"}"))
                .andExpect(status().isBadRequest());
        mvc.perform(post("/api/v1/assessments/" + id + "/decision").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVE\",\"comments\":\"  \"}"))
                .andExpect(status().isBadRequest())
                .andExpect(jsonPath("$.errors", hasItem(containsString("comments"))));

        when(decisions.record(eq(id), any())).thenReturn(new DecisionResponse(UUID.randomUUID(), id, "APPROVE",
                false, null, "Documents verified", "kc-sub-1", "dev-officer", List.of("LOAN_OFFICER"), true,
                Instant.now()));
        mvc.perform(post("/api/v1/assessments/" + id + "/decision").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"decision\":\"APPROVE\",\"comments\":\"Documents verified\"}"))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.officerId").value("kc-sub-1"))
                .andExpect(jsonPath("$.officerRoles[0]").value("LOAN_OFFICER"))
                .andExpect(jsonPath("$.officerVerified").value(true));
    }

    /** The exception the service throws for an unreachable engine. */
    static final class AssessmentServiceErrors {
        static ApiException unavailable() {
            return AssessmentService.toApiException(new EngineException(EngineException.Kind.UNAVAILABLE,
                    "Engine unreachable: ConnectException http://localhost:8000", List.of(), null));
        }
    }
}
