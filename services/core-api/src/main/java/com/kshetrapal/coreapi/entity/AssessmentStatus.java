package com.kshetrapal.coreapi.entity;

import java.util.Optional;

/** Mirrors the Python engine's assessment statuses. */
public enum AssessmentStatus {
    COMPLETED("completed"),
    PARTIALLY_AVAILABLE("partially_available"),
    FAILED("failed");

    private final String engineValue;

    AssessmentStatus(String engineValue) {
        this.engineValue = engineValue;
    }

    public String engineValue() {
        return engineValue;
    }

    public static Optional<AssessmentStatus> fromEngine(String value) {
        for (AssessmentStatus s : values()) {
            if (s.engineValue.equals(value)) {
                return Optional.of(s);
            }
        }
        return Optional.empty();
    }
}
