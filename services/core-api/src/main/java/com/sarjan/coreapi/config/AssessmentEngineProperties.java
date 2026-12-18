package com.sarjan.coreapi.config;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import jakarta.validation.constraints.NotNull;
import java.net.URI;
import java.time.Duration;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/** Connection settings for the Python FastAPI assessment engine ({@code SARJAN_ENGINE_*}). */
@Validated
@ConfigurationProperties("sarjan.assessment-engine")
public record AssessmentEngineProperties(
        @NotNull URI baseUrl,
        @NotNull Duration connectTimeout,
        @NotNull Duration readTimeout,
        @Min(1024) @Max(52_428_800) int maxResponseBytes) {
}
