package com.kshetrapal.coreapi.client;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.kshetrapal.coreapi.client.EngineException.Kind;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import com.kshetrapal.coreapi.support.Fixtures;
import java.math.BigDecimal;
import java.util.function.Consumer;
import org.assertj.core.api.ThrowableAssert.ThrowingCallable;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.params.ParameterizedTest;
import org.junit.jupiter.params.provider.ValueSource;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ObjectNode;

class EngineResponseParserTest {

    private final JsonMapper mapper = JsonMapper.builder().build();
    private final EngineResponseParser parser = new EngineResponseParser(mapper);

    @Test
    void completedAssessmentKeepsEngineValuesAndRawBody() {
        String body = Fixtures.engine(Fixtures.COMPLETED);
        EngineAssessment a = parser.parse(200, body);

        assertThat(a.status()).isEqualTo(AssessmentStatus.COMPLETED);
        assertThat(a.errorCode()).isNull();
        assertThat(a.risk().probability()).isEqualByComparingTo(new BigDecimal("0.059951"));
        assertThat(a.risk().score()).isEqualTo((short) 6);
        assertThat(a.risk().band()).isEqualTo("Low");
        assertThat(a.risk().modelVersion()).isEqualTo("3.0.0-xgboost-f101f302");
        assertThat(a.usesSyntheticData()).isTrue();
        assertThat(a.engineAssessmentId()).hasSize(32);
        assertThat(a.rawJson()).isSameAs(body);
    }

    @ParameterizedTest
    @ValueSource(strings = {Fixtures.PARTIAL_INSUFFICIENT, Fixtures.PARTIAL_INCOMPATIBLE})
    void partialAssessmentHasNoRisk(String fixture) {
        EngineAssessment a = parser.parse(200, Fixtures.engine(fixture));
        assertThat(a.status()).isEqualTo(AssessmentStatus.PARTIALLY_AVAILABLE);
        assertThat(a.risk()).isNull();
        assertThat(a.errorCode()).isIn("INSUFFICIENT_INDICATOR_DATA", "INCOMPATIBLE_FEATURE_SOURCE");
    }

    @Test
    void failedAssessmentsFrom404And422AreStorable() {
        EngineAssessment geometry = parser.parse(422, Fixtures.engine(Fixtures.FAILED_GEOMETRY));
        assertThat(geometry.status()).isEqualTo(AssessmentStatus.FAILED);
        assertThat(geometry.errorCode()).isEqualTo("INVALID_GEOMETRY");
        assertThat(geometry.risk()).isNull();

        EngineAssessment unknown = parser.parse(404, Fixtures.engine(Fixtures.FAILED_UNKNOWN_PARCEL));
        assertThat(unknown.errorCode()).isEqualTo("PARCEL_NOT_FOUND");
    }

    @Test
    void fastApiValidationErrorBecomesRejectedRequestWithFieldMessages() {
        assertKind(() -> parser.parse(422, Fixtures.engine(Fixtures.FASTAPI_VALIDATION)), Kind.REJECTED_REQUEST,
                e -> assertThat(e.publicDetails()).isNotEmpty().noneMatch(d -> d.startsWith("body")));
    }

    @ParameterizedTest
    @ValueSource(ints = {500, 502, 503, 504})
    void serverErrorsAreNeverStored(int status) {
        assertKind(() -> parser.parse(status, Fixtures.engine(Fixtures.FAILED_GEOMETRY)), Kind.ENGINE_ERROR, e -> { });
    }

    @Test
    void nonJsonAndNonObjectBodiesAreInvalid() {
        assertKind(() -> parser.parse(200, "<html>proxy error</html>"), Kind.INVALID_RESPONSE, e -> { });
        assertKind(() -> parser.parse(200, "[1,2]"), Kind.INVALID_RESPONSE, e -> { });
        assertKind(() -> parser.parse(200, ""), Kind.INVALID_RESPONSE, e -> { });
    }

    @Test
    void partialAssessmentCarryingAScoreIsRejected() {
        ObjectNode partial = node(Fixtures.PARTIAL_INSUFFICIENT);
        partial.set("risk_prediction", node(Fixtures.COMPLETED).get("risk_prediction"));
        assertKind(() -> parser.parse(200, partial.toString()), Kind.INVALID_RESPONSE,
                e -> assertThat(e.getMessage()).contains("risk prediction"));
    }

    @Test
    void failedAssessmentCarryingAnExplanationIsRejected() {
        ObjectNode failed = node(Fixtures.FAILED_GEOMETRY);
        failed.set("explainability", node(Fixtures.COMPLETED).get("explainability"));
        assertKind(() -> parser.parse(422, failed.toString()), Kind.INVALID_RESPONSE, e -> { });
    }

    @Test
    void completedWithInconsistentScoreIsRejected() {
        ObjectNode c = node(Fixtures.COMPLETED);
        ((ObjectNode) c.get("risk_prediction")).put("risk_score", 60);
        assertKind(() -> parser.parse(200, c.toString()), Kind.INVALID_RESPONSE,
                e -> assertThat(e.getMessage()).contains("inconsistent"));
    }

    @Test
    void completedWithOutOfRangeProbabilityOrUnknownBandIsRejected() {
        ObjectNode p = node(Fixtures.COMPLETED);
        ((ObjectNode) p.get("risk_prediction")).put("predicted_high_risk_probability", 1.5);
        assertKind(() -> parser.parse(200, p.toString()), Kind.INVALID_RESPONSE, e -> { });

        ObjectNode b = node(Fixtures.COMPLETED);
        ((ObjectNode) b.get("risk_prediction")).put("risk_band", "Very Low");
        assertKind(() -> parser.parse(200, b.toString()), Kind.INVALID_RESPONSE, e -> { });
    }

    @Test
    void completedWithoutExplanationOrModelVersionIsRejected() {
        ObjectNode noShap = node(Fixtures.COMPLETED);
        noShap.putNull("explainability");
        assertKind(() -> parser.parse(200, noShap.toString()), Kind.INVALID_RESPONSE, e -> { });

        ObjectNode noVersion = node(Fixtures.COMPLETED);
        ((ObjectNode) noVersion.get("risk_prediction")).remove("model_version");
        assertKind(() -> parser.parse(200, noVersion.toString()), Kind.INVALID_RESPONSE, e -> { });
    }

    @Test
    void missingDisclaimersAreRejected() {
        ObjectNode c = node(Fixtures.COMPLETED);
        c.remove("disclaimers");
        assertKind(() -> parser.parse(200, c.toString()), Kind.INVALID_RESPONSE, e -> { });
    }

    @Test
    void statusAndHttpCodeMustAgree() {
        assertKind(() -> parser.parse(422, Fixtures.engine(Fixtures.COMPLETED)), Kind.INVALID_RESPONSE, e -> { });
        assertKind(() -> parser.parse(200, Fixtures.engine(Fixtures.FAILED_GEOMETRY)), Kind.INVALID_RESPONSE, e -> { });
        assertKind(() -> parser.parse(400, Fixtures.engine(Fixtures.FAILED_GEOMETRY)), Kind.ENGINE_ERROR, e -> { });
    }

    @Test
    void unknownStatusIsRejected() {
        ObjectNode c = node(Fixtures.COMPLETED);
        c.put("status", "approved");
        assertKind(() -> parser.parse(200, c.toString()), Kind.INVALID_RESPONSE, e -> { });
    }

    private ObjectNode node(String fixture) {
        return (ObjectNode) mapper.readTree(Fixtures.engine(fixture));
    }

    private static void assertKind(ThrowingCallable call, Kind kind, Consumer<EngineException> more) {
        assertThatThrownBy(call).isInstanceOfSatisfying(EngineException.class, e -> {
            assertThat(e.kind()).isEqualTo(kind);
            more.accept(e);
        });
    }
}
