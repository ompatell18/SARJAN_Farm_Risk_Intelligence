package com.kshetrapal.coreapi.controller;

import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.client.NarrativeEngineClient;
import com.kshetrapal.coreapi.dto.NarrativeRequests.BriefRequest;
import com.kshetrapal.coreapi.dto.NarrativeRequests.DraftCommentRequest;
import com.kshetrapal.coreapi.dto.NarrativeRequests.FarmerLetterRequest;
import com.kshetrapal.coreapi.dto.NarrativeRequests.OverrideCoachRequest;
import com.kshetrapal.coreapi.dto.NarrativeRequests.ReportRequest;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.security.Roles;
import jakarta.validation.Valid;
import java.util.LinkedHashMap;
import java.util.Map;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.JsonNode;

/**
 * Tier-1 OpenAI narrative passthrough. The controller enforces Keycloak auth (via SecurityConfig),
 * forwards the validated payload to the Python engine's narrative endpoints, and reshapes known
 * engine errors into stable {@code ApiException}s the web app already handles.
 */
@RestController
@RequestMapping(path = "/api/v1/narrative", produces = MediaType.APPLICATION_JSON_VALUE)
public class NarrativeController {

    private final NarrativeEngineClient engine;

    public NarrativeController(NarrativeEngineClient engine) {
        this.engine = engine;
    }

    @GetMapping("/health")
    @PreAuthorize(Roles.USE_NARRATIVE)
    public JsonNode health() {
        try {
            return engine.health();
        } catch (EngineException e) {
            throw map(e);
        }
    }

    @PostMapping(path = "/brief", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.USE_NARRATIVE)
    public JsonNode brief(@Valid @RequestBody BriefRequest request) {
        return forward("/api/v1/narrative/brief", Map.of("assessment", request.assessment()));
    }

    @PostMapping(path = "/draft-comment", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.DRAFT_DECISION_NARRATIVE)
    public JsonNode draftComment(@Valid @RequestBody DraftCommentRequest request) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("assessment", request.assessment());
        body.put("decision", request.decision());
        if (request.officerNote() != null && !request.officerNote().isBlank()) {
            body.put("officer_note", request.officerNote());
        }
        return forward("/api/v1/narrative/draft-comment", body);
    }

    @PostMapping(path = "/override-coach", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.DRAFT_DECISION_NARRATIVE)
    public JsonNode overrideCoach(@Valid @RequestBody OverrideCoachRequest request) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("assessment", request.assessment());
        body.put("decision", request.decision());
        if (request.officerReason() != null && !request.officerReason().isBlank()) {
            body.put("officer_reason", request.officerReason());
        }
        return forward("/api/v1/narrative/override-coach", body);
    }

    @PostMapping(path = "/farmer-letter", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.USE_NARRATIVE)
    public JsonNode farmerLetter(@Valid @RequestBody FarmerLetterRequest request) {
        return forward("/api/v1/narrative/farmer-letter",
                Map.of("assessment", request.assessment(), "language", request.language()));
    }

    @PostMapping(path = "/report", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.USE_NARRATIVE)
    public JsonNode report(@Valid @RequestBody ReportRequest request) {
        Map<String, Object> body = new LinkedHashMap<>();
        body.put("assessment", request.assessment());
        body.put("decision", request.decision());
        body.put("audience", request.audience());
        body.put("language", request.language());
        return forward("/api/v1/narrative/report", body);
    }

    private JsonNode forward(String path, Object body) {
        try {
            return engine.post(path, body);
        } catch (EngineException e) {
            throw map(e);
        }
    }

    private static ApiException map(EngineException e) {
        return switch (e.kind()) {
            case UNAVAILABLE -> new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "NARRATIVE_DISABLED",
                    e.getMessage() == null || e.getMessage().isBlank()
                            ? "AI narrative is currently unavailable." : e.getMessage());
            case TIMEOUT -> new ApiException(HttpStatus.GATEWAY_TIMEOUT, "NARRATIVE_TIMEOUT",
                    "The AI narrative provider did not respond in time; please retry.");
            case REJECTED_REQUEST -> new ApiException(HttpStatus.UNPROCESSABLE_ENTITY, "NARRATIVE_INVALID",
                    e.getMessage() == null ? "The narrative request was rejected." : e.getMessage());
            default -> new ApiException(HttpStatus.BAD_GATEWAY, "NARRATIVE_FAILED",
                    "The AI narrative provider failed; please retry.");
        };
    }
}
