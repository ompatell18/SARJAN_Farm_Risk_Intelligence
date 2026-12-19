package com.kshetrapal.coreapi.client;

import com.kshetrapal.coreapi.client.EngineException.Kind;
import com.kshetrapal.coreapi.config.AssessmentEngineProperties;
import java.io.IOException;
import java.io.InputStream;
import java.net.ConnectException;
import java.net.UnknownHostException;
import java.net.http.HttpConnectTimeoutException;
import java.net.http.HttpTimeoutException;
import java.nio.charset.StandardCharsets;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Component;
import org.springframework.web.client.ResourceAccessException;
import org.springframework.web.client.RestClient;
import org.springframework.web.client.RestClientException;
import tools.jackson.databind.ObjectMapper;

/**
 * HTTP client for the Python assessment engine ({@code POST /api/v1/assessment/farm}).
 *
 * <p>Never throws a transport exception to callers: every failure becomes an {@link EngineException} of a
 * known kind. The request body (loan amount, boundary) is never logged.
 */
@Component
public class AssessmentEngineClient {

    static final String ASSESS_PATH = "/api/v1/assessment/farm";
    static final String MODEL_INFO_PATH = "/api/v1/model/info";
    private static final Logger log = LoggerFactory.getLogger(AssessmentEngineClient.class);

    private final RestClient restClient;
    private final ObjectMapper mapper;
    private final EngineResponseParser parser;
    private final int maxResponseBytes;

    public AssessmentEngineClient(RestClient assessmentEngineRestClient, ObjectMapper mapper,
                                  EngineResponseParser parser, AssessmentEngineProperties props) {
        this.restClient = assessmentEngineRestClient;
        this.mapper = mapper;
        this.parser = parser;
        this.maxResponseBytes = props.maxResponseBytes();
    }

    public EngineAssessment assess(EngineAssessmentRequest request) {
        String json = mapper.writeValueAsString(request);
        long start = System.nanoTime();
        RawResponse raw;
        try {
            raw = restClient.post()
                    .uri(ASSESS_PATH)
                    .contentType(MediaType.APPLICATION_JSON)
                    .accept(MediaType.APPLICATION_JSON)
                    .body(json)
                    .exchange((req, res) -> new RawResponse(res.getStatusCode().value(), read(res.getBody())), true);
        } catch (ResourceAccessException e) {
            throw transportFailure(e);
        } catch (RestClientException e) {
            throw new EngineException(Kind.ENGINE_ERROR, "Engine call failed: " + e.getClass().getSimpleName(),
                    java.util.List.of(), e);
        }
        long ms = (System.nanoTime() - start) / 1_000_000;
        if (raw.body() == null) {
            log.warn("engine call http={} durationMs={} outcome=response_too_large", raw.status(), ms);
            throw new EngineException(Kind.INVALID_RESPONSE, "Engine response exceeds " + maxResponseBytes + " bytes");
        }
        try {
            EngineAssessment result = parser.parse(raw.status(), raw.body());
            log.info("engine call http={} durationMs={} status={} errorCode={}", raw.status(), ms,
                    result.status(), result.errorCode() == null ? "-" : result.errorCode());
            return result;
        } catch (EngineException e) {
            log.warn("engine call http={} durationMs={} outcome={} reason={}", raw.status(), ms, e.kind(), e.getMessage());
            throw e;
        }
    }

    /** Active model metadata, unchanged. Only a 200 with a JSON object body is accepted. */
    public tools.jackson.databind.JsonNode modelInfo() {
        RawResponse raw;
        try {
            raw = restClient.get()
                    .uri(MODEL_INFO_PATH)
                    .accept(MediaType.APPLICATION_JSON)
                    .exchange((req, res) -> new RawResponse(res.getStatusCode().value(), read(res.getBody())), true);
        } catch (ResourceAccessException e) {
            throw transportFailure(e);
        } catch (RestClientException e) {
            throw new EngineException(Kind.ENGINE_ERROR, "Engine call failed: " + e.getClass().getSimpleName(),
                    java.util.List.of(), e);
        }
        if (raw.status() != 200) {
            log.warn("engine model-info http={}", raw.status());
            throw new EngineException(Kind.ENGINE_ERROR, "Engine model-info returned HTTP " + raw.status());
        }
        try {
            tools.jackson.databind.JsonNode node = raw.body() == null ? null : mapper.readTree(raw.body());
            if (node == null || !node.isObject() || !node.has("model_version")) {
                throw new EngineException(Kind.INVALID_RESPONSE, "Engine model-info response is not a model description");
            }
            return node;
        } catch (tools.jackson.core.JacksonException e) {
            throw new EngineException(Kind.INVALID_RESPONSE, "Engine model-info response is not JSON");
        }
    }

    /** Reads at most maxResponseBytes; returns null when the body is larger. */
    private String read(InputStream in) throws IOException {
        if (in == null) {
            return "";
        }
        byte[] bytes = in.readNBytes(maxResponseBytes + 1);
        if (bytes.length > maxResponseBytes) {
            return null;
        }
        return new String(bytes, StandardCharsets.UTF_8);
    }

    private static EngineException transportFailure(ResourceAccessException e) {
        Throwable root = e;
        while (root.getCause() != null && root.getCause() != root) {
            root = root.getCause();
            if (root instanceof HttpConnectTimeoutException || root instanceof ConnectException
                    || root instanceof UnknownHostException) {
                log.warn("engine call outcome=UNAVAILABLE cause={}", root.getClass().getSimpleName());
                return new EngineException(Kind.UNAVAILABLE, "Engine unreachable: " + root.getClass().getSimpleName(),
                        java.util.List.of(), e);
            }
            if (root instanceof HttpTimeoutException) {
                log.warn("engine call outcome=TIMEOUT");
                return new EngineException(Kind.TIMEOUT, "Engine did not respond in time", java.util.List.of(), e);
            }
        }
        log.warn("engine call outcome=UNAVAILABLE cause={}", root.getClass().getSimpleName());
        return new EngineException(Kind.UNAVAILABLE, "Engine I/O failure: " + root.getClass().getSimpleName(),
                java.util.List.of(), e);
    }

    private record RawResponse(int status, String body) {
    }
}
