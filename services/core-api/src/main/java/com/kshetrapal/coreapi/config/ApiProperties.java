package com.kshetrapal.coreapi.config;

import jakarta.validation.constraints.Max;
import jakarta.validation.constraints.Min;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/** API behaviour limits ({@code kshetrapal.api.*}). */
@Validated
@ConfigurationProperties("kshetrapal.api")
public record ApiProperties(@Min(1) @Max(500) int maxPageSize, @Min(1) @Max(500) int defaultPageSize) {
}
