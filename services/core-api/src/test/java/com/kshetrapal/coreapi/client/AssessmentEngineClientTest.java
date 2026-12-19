package com.kshetrapal.coreapi.client;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

import com.kshetrapal.coreapi.client.EngineException.Kind;
import com.kshetrapal.coreapi.config.AppConfig;
import com.kshetrapal.coreapi.config.AssessmentEngineProperties;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import com.kshetrapal.coreapi.support.Fixtures;
import com.kshetrapal.coreapi.support.StubEngine;
import java.io.IOException;
import java.math.BigDecimal;
import java.net.ServerSocket;
import java.net.URI;
import java.time.Duration;
import org.junit.jupiter.api.AfterAll;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

/** The real HTTP client against an in-process stub engine (no Spring context). */
class AssessmentEngineClientTest {

    private static final StubEngine STUB = new StubEngine();
    private final JsonMapper mapper = JsonMapper.builder().build();

    @AfterAll
    static void stop() {
        STUB.close();
    }

    @BeforeEach
    void reset() {
        STUB.reset();
    }

    private AssessmentEngineClient client(String baseUrl, Duration readTimeout, int maxBytes) {
        AssessmentEngineProperties props = new AssessmentEngineProperties(URI.create(baseUrl),
                Duration.ofMillis(500), readTimeout, maxBytes);
        RestClient rest = new AppConfig().assessmentEngineRestClient(RestClient.builder(), props);
        return new AssessmentEngineClient(rest, mapper, new EngineResponseParser(mapper), props);
    }

    private AssessmentEngineClient client() {
        return client(STUB.baseUrl(), Duration.ofSeconds(5), 5_242_880);
    }

    static EngineAssessmentRequest request() {
        return new EngineAssessmentRequest("SYN-PB-LDH-000001", Fixtures.VALID_POLYGON, 4326, new BigDecimal("1.10"),
                "ALLUVIAL", new EngineAssessmentRequest.LoanTerms(new BigDecimal("55000.00"), new BigDecimal("1.1"),
                null, "WHEAT", "RABI_2023_24"), false);
    }

    @Test
    void completedResponseIsParsedAndRequestUsesEngineContract() {
        STUB.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        EngineAssessment a = client().assess(request());

        assertThat(a.status()).isEqualTo(AssessmentStatus.COMPLETED);
        assertThat(a.risk().score()).isEqualTo((short) 6);

        JsonNode sent = mapper.readTree(STUB.requests().getFirst());
        assertThat(sent.path("parcel_id").asString()).isEqualTo("SYN-PB-LDH-000001");
        assertThat(sent.path("boundary_wkt").asString()).startsWith("POLYGON");
        assertThat(sent.path("crs_epsg").asInt()).isEqualTo(4326);
        assertThat(sent.path("store_result").booleanValue()).isFalse();
        assertThat(sent.path("loan_terms").path("loan_amount_inr").decimalValue()).isEqualByComparingTo("55000");
        assertThat(sent.path("loan_terms").path("loan_to_sof_ratio").decimalValue()).isEqualByComparingTo("1.1");
        assertThat(sent.path("loan_terms").has("scale_of_finance_inr_ha")).as("nulls are omitted").isFalse();
        assertThat(sent.path("loan_terms").path("financed_season").asString()).isEqualTo("RABI_2023_24");
    }

    @Test
    void partialAndFailedResponsesAreReturned() {
        STUB.respond(200, Fixtures.engine(Fixtures.PARTIAL_INSUFFICIENT));
        assertThat(client().assess(request()).status()).isEqualTo(AssessmentStatus.PARTIALLY_AVAILABLE);

        STUB.respond(422, Fixtures.engine(Fixtures.FAILED_GEOMETRY));
        assertThat(client().assess(request()).errorCode()).isEqualTo("INVALID_GEOMETRY");

        STUB.respond(404, Fixtures.engine(Fixtures.FAILED_UNKNOWN_PARCEL));
        assertThat(client().assess(request()).errorCode()).isEqualTo("PARCEL_NOT_FOUND");
    }

    @Test
    void validationErrorIsRejectedRequest() {
        STUB.respond(422, Fixtures.engine(Fixtures.FASTAPI_VALIDATION));
        assertThatThrownBy(() -> client().assess(request())).isInstanceOfSatisfying(EngineException.class,
                e -> assertThat(e.kind()).isEqualTo(Kind.REJECTED_REQUEST));
    }

    @Test
    void serverErrorIsEngineError() {
        STUB.respond(500, "{\"error\":\"Internal server error\",\"status_code\":500}");
        assertThatThrownBy(() -> client().assess(request())).isInstanceOfSatisfying(EngineException.class,
                e -> assertThat(e.kind()).isEqualTo(Kind.ENGINE_ERROR));
    }

    @Test
    void slowEngineTimesOut() {
        STUB.respond(200, Fixtures.engine(Fixtures.COMPLETED), 2_000);
        AssessmentEngineClient c = client(STUB.baseUrl(), Duration.ofMillis(300), 5_242_880);
        long start = System.nanoTime();
        assertThatThrownBy(() -> c.assess(request())).isInstanceOfSatisfying(EngineException.class,
                e -> assertThat(e.kind()).isEqualTo(Kind.TIMEOUT));
        assertThat(Duration.ofNanos(System.nanoTime() - start)).isLessThan(Duration.ofMillis(1_800));
    }

    @Test
    void unreachableEngineIsUnavailable() throws IOException {
        int closedPort;
        try (ServerSocket s = new ServerSocket(0)) {
            closedPort = s.getLocalPort();
        }
        AssessmentEngineClient c = client("http://127.0.0.1:" + closedPort, Duration.ofSeconds(2), 5_242_880);
        assertThatThrownBy(() -> c.assess(request())).isInstanceOfSatisfying(EngineException.class,
                e -> assertThat(e.kind()).isEqualTo(Kind.UNAVAILABLE));
    }

    @Test
    void oversizedResponseIsInvalid() {
        STUB.respond(200, Fixtures.engine(Fixtures.COMPLETED));
        AssessmentEngineClient c = client(STUB.baseUrl(), Duration.ofSeconds(5), 2_048);
        assertThatThrownBy(() -> c.assess(request())).isInstanceOfSatisfying(EngineException.class,
                e -> assertThat(e.kind()).isEqualTo(Kind.INVALID_RESPONSE));
    }

    @Test
    void unexpectedBodyIsInvalid() {
        STUB.respond(200, "{\"hello\":\"world\"}");
        assertThatThrownBy(() -> client().assess(request())).isInstanceOfSatisfying(EngineException.class,
                e -> assertThat(e.kind()).isEqualTo(Kind.INVALID_RESPONSE));
    }
}
