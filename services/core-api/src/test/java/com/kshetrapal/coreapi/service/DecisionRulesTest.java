package com.kshetrapal.coreapi.service;

import static org.assertj.core.api.Assertions.assertThat;

import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.entity.ApplicationStatus;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import com.kshetrapal.coreapi.entity.OfficerDecisionType;
import com.kshetrapal.coreapi.exception.ApiException;
import java.util.List;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.CsvSource;
import org.junit.jupiter.params.provider.EnumSource;
import org.springframework.http.HttpStatus;

class DecisionRulesTest {

    @ParameterizedTest(name = "{0} {1} {2} -> override={3}")
    @CsvSource({
            "COMPLETED, Low, APPROVE, false",
            "COMPLETED, Low, REJECT, true",
            "COMPLETED, Medium, APPROVE, false",
            "COMPLETED, Medium, REJECT, false",
            "COMPLETED, High, APPROVE, true",
            "COMPLETED, High, REJECT, false",
            "COMPLETED, High, REFER_FOR_REVIEW, false",
            "PARTIALLY_AVAILABLE, , APPROVE, true",
            "PARTIALLY_AVAILABLE, , REJECT, true",
            "PARTIALLY_AVAILABLE, , REQUEST_MORE_INFORMATION, false",
            "PARTIALLY_AVAILABLE, , REFER_FOR_REVIEW, false"
    })
    void overrideRules(AssessmentStatus status, String band, OfficerDecisionType decision, boolean override) {
        assertThat(DecisionService.isOverride(status, band, decision)).isEqualTo(override);
    }

    @ParameterizedTest
    @EnumSource(AssessmentStatus.class)
    void applicationStatusNeverImpliesALoanDecision(AssessmentStatus status) {
        assertThat(ApplicationStatus.forAssessment(status).name()).doesNotContain("APPROV", "REJECT");
    }

    @ParameterizedTest
    @CsvSource({
            "UNAVAILABLE, SERVICE_UNAVAILABLE, ENGINE_UNAVAILABLE",
            "TIMEOUT, GATEWAY_TIMEOUT, ENGINE_TIMEOUT",
            "ENGINE_ERROR, BAD_GATEWAY, ENGINE_ERROR",
            "INVALID_RESPONSE, BAD_GATEWAY, ENGINE_INVALID_RESPONSE",
            "REJECTED_REQUEST, UNPROCESSABLE_CONTENT, ENGINE_REJECTED_REQUEST"
    })
    void engineFailuresMapToControlledErrorsWithoutInternalDetail(EngineException.Kind kind, HttpStatus status, String code) {
        EngineException e = new EngineException(kind, "internal: http://10.0.0.5:8000 refused", List.of(), null);
        ApiException api = AssessmentService.toApiException(e);
        assertThat(api.status()).isEqualTo(status);
        assertThat(api.code()).isEqualTo(code);
        assertThat(api.getMessage()).doesNotContain("10.0.0.5", "http://", "refused").contains("No assessment was created");
    }
}
