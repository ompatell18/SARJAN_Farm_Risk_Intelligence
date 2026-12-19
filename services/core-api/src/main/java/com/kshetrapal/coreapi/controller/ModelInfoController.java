package com.kshetrapal.coreapi.controller;

import com.kshetrapal.coreapi.client.AssessmentEngineClient;
import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.security.Roles;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import tools.jackson.databind.JsonNode;

/**
 * Metadata of the active risk model, passed through unchanged from the Python engine
 * ({@code GET /api/v1/model/info}): version, features, evaluation metrics, synthetic-data warning.
 */
@RestController
@RequestMapping(path = "/api/v1/model-info", produces = MediaType.APPLICATION_JSON_VALUE)
public class ModelInfoController {

    private final AssessmentEngineClient engine;

    public ModelInfoController(AssessmentEngineClient engine) {
        this.engine = engine;
    }

    @GetMapping
    @PreAuthorize(Roles.VIEW_MODEL_INFO)
    public JsonNode modelInfo() {
        try {
            return engine.modelInfo();
        } catch (EngineException e) {
            throw switch (e.kind()) {
                case UNAVAILABLE -> new ApiException(HttpStatus.SERVICE_UNAVAILABLE, "ENGINE_UNAVAILABLE",
                        "The assessment engine is unavailable; retry later.");
                case TIMEOUT -> new ApiException(HttpStatus.GATEWAY_TIMEOUT, "ENGINE_TIMEOUT",
                        "The assessment engine did not respond in time; retry later.");
                default -> new ApiException(HttpStatus.BAD_GATEWAY, "MODEL_INFO_UNAVAILABLE",
                        "The assessment engine could not provide model information.");
            };
        }
    }
}
