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
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * HTTP client for the Python engine's narrative endpoints ({@code /api/v1/narrative/*}).
 *
 * <p>Reuses the engine RestClient bean. Responses are returned as a raw {@link JsonNode} so the
 * controller can pass them through without re-typing. Every transport failure becomes an
 * {@link EngineException} of a known kind; the assessment body is never logged.
 */
@Component
public class NarrativeEngineClient {

    private static final Logger log = LoggerFactory.getLogger(NarrativeEngineClient.class);

    private final RestClient restClient;
    private final ObjectMapper mapper;
    private final int maxResponseBytes;

    public NarrativeEngineClient(RestClient assessmentEngineRestClient, ObjectMapper mapper,
                                 AssessmentEngineProperties props) {
        this.restClient = assessmentEngineRestClient;
        this.mapper = mapper;
        this.maxResponseBytes = props.maxResponseBytes();
    }

    public JsonNode post(String path, Object body) {
        String json = mapper.writeValueAsString(body);
        long start = System.nanoTime();
        RawResponse raw;
        try {
            raw = restClient.post()
                    .uri(path)
                    .contentType(MediaType.APPLICATION_JSON)
                    .accept(MediaType.APPLICATION_JSON)
                    .body(json)
                    .exchange((req, res) -> new RawResponse(res.getStatusCode().value(), read(res.getBody())), true);
        } catch (ResourceAccessException e) {
            throw transportFailure(e);
        } catch (RestClientException e) {
            throw new EngineException(Kind.ENGINE_ERROR, "Narrative call failed: " + e.getClass().getSimpleName(),
                    java.util.List.of(), e);
        }
        long ms = (System.nanoTime() - start) / 1_000_000;
        log.info("narrative call path={} http={} durationMs={}", path, raw.status(), ms);
        if (raw.body() == null) {
            throw new EngineException(Kind.INVALID_RESPONSE,
                    "Narrative response exceeds " + maxResponseBytes + " bytes");
        }
        JsonNode node;
        try {
            node = mapper.readTree(raw.body());
        } catch (JacksonException e) {
            throw new EngineException(Kind.INVALID_RESPONSE, "Narrative response is not JSON");
        }
        if (raw.status() == 503) {
            String reason = extractError(node, "Narrative provider is disabled");
            throw new EngineException(Kind.UNAVAILABLE, reason);
        }
        if (raw.status() == 422) {
            String reason = extractError(node, "Narrative request was rejected");
            throw new EngineException(Kind.REJECTED_REQUEST, reason);
        }
        if (raw.status() == 502) {
            String reason = extractError(node, "Narrative provider failed");
            throw new EngineException(Kind.ENGINE_ERROR, reason);
        }
        if (raw.status() != 200) {
            throw new EngineException(Kind.ENGINE_ERROR, "Narrative returned HTTP " + raw.status());
        }
        if (!node.isObject() || !node.has("text") || !node.has("meta")) {
            throw new EngineException(Kind.INVALID_RESPONSE, "Narrative response has an unexpected shape");
        }
        return node;
    }

    public JsonNode health() {
        RawResponse raw;
        try {
            raw = restClient.get()
                    .uri("/api/v1/narrative/health")
                    .accept(MediaType.APPLICATION_JSON)
                    .exchange((req, res) -> new RawResponse(res.getStatusCode().value(), read(res.getBody())), true);
        } catch (ResourceAccessException e) {
            throw transportFailure(e);
        } catch (RestClientException e) {
            throw new EngineException(Kind.ENGINE_ERROR, "Narrative health failed: " + e.getClass().getSimpleName());
        }
        if (raw.status() != 200 || raw.body() == null) {
            throw new EngineException(Kind.ENGINE_ERROR, "Narrative health HTTP " + raw.status());
        }
        try {
            return mapper.readTree(raw.body());
        } catch (JacksonException e) {
            throw new EngineException(Kind.INVALID_RESPONSE, "Narrative health response is not JSON");
        }
    }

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

    private static String extractError(JsonNode node, String fallback) {
        if (node != null && node.has("error") && node.get("error").isTextual()) {
            return node.get("error").asString();
        }
        if (node != null && node.has("detail") && node.get("detail").isTextual()) {
            return node.get("detail").asString();
        }
        return fallback;
    }

    private static EngineException transportFailure(ResourceAccessException e) {
        Throwable root = e;
        while (root.getCause() != null && root.getCause() != root) {
            root = root.getCause();
            if (root instanceof HttpConnectTimeoutException || root instanceof ConnectException
                    || root instanceof UnknownHostException) {
                return new EngineException(Kind.UNAVAILABLE, "Engine unreachable: " + root.getClass().getSimpleName(),
                        java.util.List.of(), e);
            }
            if (root instanceof HttpTimeoutException) {
                return new EngineException(Kind.TIMEOUT, "Engine did not respond in time",
                        java.util.List.of(), e);
            }
        }
        return new EngineException(Kind.UNAVAILABLE, "Engine I/O failure: " + root.getClass().getSimpleName(),
                java.util.List.of(), e);
    }

    private record RawResponse(int status, String body) {
    }
}
