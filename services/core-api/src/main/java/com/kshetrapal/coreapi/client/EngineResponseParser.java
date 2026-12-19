package com.kshetrapal.coreapi.client;

import com.kshetrapal.coreapi.client.EngineException.Kind;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.ArrayList;
import java.util.List;
import java.util.Set;
import java.util.regex.Pattern;
import org.springframework.stereotype.Component;
import tools.jackson.core.JacksonException;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;

/**
 * Turns an engine HTTP response into a validated {@link EngineAssessment} or an {@link EngineException}.
 *
 * <p>Rules (see docs/05-backend/fastapi_integration.md):
 * <ul>
 *   <li>HTTP 200 with status completed / partially_available, or HTTP 404 / 422 with status failed, is an
 *       assessment that may be stored.</li>
 *   <li>A score is accepted only for {@code completed}; a {@code partially_available} or {@code failed}
 *       response that carries a score or explanation is rejected as inconsistent, so a withheld score can
 *       never surface through the backend.</li>
 *   <li>A completed response must have probability in [0, 1], a score in [0, 100] consistent with it
 *       (score = probability x 100, rounded), a known band, a model version and an explanation.</li>
 *   <li>FastAPI request-validation errors (HTTP 422 without an assessment body) become REJECTED_REQUEST;
 *       any 5xx becomes ENGINE_ERROR and is never stored.</li>
 * </ul>
 */
@Component
public class EngineResponseParser {

    private static final Pattern ENGINE_ID = Pattern.compile("^[0-9a-f]{32}$");
    private static final Set<String> BANDS = Set.of("Low", "Medium", "High");
    private static final Set<Integer> FAILED_STATUSES = Set.of(404, 422);

    private final ObjectMapper mapper;

    public EngineResponseParser(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    public EngineAssessment parse(int httpStatus, String body) {
        if (httpStatus >= 500) {
            throw new EngineException(Kind.ENGINE_ERROR, "Engine returned HTTP " + httpStatus);
        }
        JsonNode root;
        try {
            root = mapper.readTree(body == null ? "" : body);
        } catch (JacksonException e) {
            throw new EngineException(Kind.INVALID_RESPONSE, "Engine response is not JSON (HTTP " + httpStatus + ")");
        }
        if (root == null || !root.isObject()) {
            throw new EngineException(Kind.INVALID_RESPONSE, "Engine response is not a JSON object");
        }
        if (!root.has("status") && httpStatus == 422 && root.path("detail").isArray()) {
            throw new EngineException(Kind.REJECTED_REQUEST, "Engine rejected the request", validationMessages(root), null);
        }
        AssessmentStatus status = AssessmentStatus.fromEngine(text(root, "status"))
                .orElseThrow(() -> invalid("missing or unknown assessment status (HTTP " + httpStatus + ")"));

        boolean httpConsistent = switch (status) {
            case COMPLETED, PARTIALLY_AVAILABLE -> httpStatus == 200;
            case FAILED -> FAILED_STATUSES.contains(httpStatus);
        };
        if (!httpConsistent) {
            if (status == AssessmentStatus.FAILED && httpStatus >= 400) {
                throw new EngineException(Kind.ENGINE_ERROR, "Engine reported a failed assessment with HTTP " + httpStatus);
            }
            throw invalid("status " + status + " with HTTP " + httpStatus);
        }

        String engineId = text(root, "assessment_id");
        if (engineId == null || !ENGINE_ID.matcher(engineId).matches()) {
            throw invalid("missing or malformed assessment_id");
        }
        if (!root.path("disclaimers").isObject() || root.path("disclaimers").isEmpty()) {
            throw invalid("disclaimers are missing");
        }

        JsonNode prediction = root.path("risk_prediction");
        JsonNode explanation = root.path("explainability");
        String errorCode = text(root.path("error"), "code");
        EngineAssessment.Risk risk = null;

        if (status == AssessmentStatus.COMPLETED) {
            if (errorCode != null) {
                throw invalid("completed assessment carries an error");
            }
            risk = risk(prediction);
            if (!explanation.isObject() || !explanation.path("reason_codes").isArray()
                    || explanation.path("reason_codes").isEmpty() || !explanation.path("shap_values").isObject()) {
                throw invalid("completed assessment without SHAP values and reason codes");
            }
        } else {
            if (present(prediction) || present(explanation)) {
                throw invalid(status + " assessment carries a risk prediction or explanation");
            }
            if (errorCode == null || errorCode.isBlank()) {
                throw invalid(status + " assessment without an error code");
            }
        }

        JsonNode synthetic = root.path("data_provenance").path("summary").path("uses_synthetic_data");
        Boolean usesSynthetic = synthetic.isBoolean() ? synthetic.booleanValue() : null;
        return new EngineAssessment(httpStatus, engineId, status, errorCode, risk, usesSynthetic, body);
    }

    private EngineAssessment.Risk risk(JsonNode p) {
        if (!p.isObject()) {
            throw invalid("completed assessment without risk_prediction");
        }
        JsonNode prob = p.path("predicted_high_risk_probability");
        JsonNode score = p.path("risk_score");
        String band = text(p, "risk_band");
        String version = text(p, "model_version");
        if (!prob.isNumber() || prob.doubleValue() < 0 || prob.doubleValue() > 1 || Double.isNaN(prob.doubleValue())) {
            throw invalid("probability missing or outside [0, 1]");
        }
        if (!score.isIntegralNumber() || score.intValue() < 0 || score.intValue() > 100) {
            throw invalid("risk_score missing or outside [0, 100]");
        }
        // score = probability x 100 rounded (Python rounds half to even, hence the 0.5 tolerance)
        if (Math.abs(score.intValue() - prob.doubleValue() * 100) > 0.5 + 1e-9) {
            throw invalid("risk_score inconsistent with probability");
        }
        if (band == null || !BANDS.contains(band)) {
            throw invalid("unknown risk_band");
        }
        if (version == null || version.isBlank() || version.length() > 64) {
            throw invalid("model_version missing");
        }
        return new EngineAssessment.Risk(prob.decimalValue().setScale(6, RoundingMode.HALF_EVEN),
                (short) score.intValue(), band, version);
    }

    private static List<String> validationMessages(JsonNode root) {
        List<String> out = new ArrayList<>();
        for (JsonNode d : root.path("detail")) {
            List<String> loc = new ArrayList<>();
            for (JsonNode l : d.path("loc")) {
                if (!"body".equals(l.asString())) {
                    loc.add(l.asString());
                }
            }
            String msg = d.path("msg").asString("invalid value");
            out.add((loc.isEmpty() ? "" : String.join(".", loc) + ": ") + truncate(msg, 300));
            if (out.size() == 20) {
                break;
            }
        }
        return out;
    }

    private static boolean present(JsonNode n) {
        return !n.isMissingNode() && !n.isNull();
    }

    private static String text(JsonNode n, String field) {
        JsonNode v = n.path(field);
        return v.isString() ? v.asString() : null;
    }

    private static String truncate(String s, int max) {
        return s.length() <= max ? s : s.substring(0, max) + "...";
    }

    private static EngineException invalid(String what) {
        return new EngineException(Kind.INVALID_RESPONSE, "Invalid engine response: " + what);
    }

    /** Exposed for tests. */
    static BigDecimal scaled(double v) {
        return BigDecimal.valueOf(v).setScale(6, RoundingMode.HALF_EVEN);
    }
}
