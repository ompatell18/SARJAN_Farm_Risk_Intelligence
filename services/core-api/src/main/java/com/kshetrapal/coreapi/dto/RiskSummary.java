package com.kshetrapal.coreapi.dto;

import java.math.BigDecimal;

/** Model output for a completed assessment, as returned by the engine. */
public record RiskSummary(BigDecimal probability, int score, String band, String modelVersion) {
}
