package com.kshetrapal.coreapi.entity;

/**
 * Loan application workflow state. There is intentionally no APPROVED or REJECTED state: Kshetrapal never
 * decides a loan. A human decision is recorded separately and only moves the application to
 * {@link #DECISION_RECORDED}.
 */
public enum ApplicationStatus {
    ASSESSED,
    ASSESSMENT_INCOMPLETE,
    ASSESSMENT_FAILED,
    DECISION_RECORDED;

    public static ApplicationStatus forAssessment(AssessmentStatus status) {
        return switch (status) {
            case COMPLETED -> ASSESSED;
            case PARTIALLY_AVAILABLE -> ASSESSMENT_INCOMPLETE;
            case FAILED -> ASSESSMENT_FAILED;
        };
    }
}
