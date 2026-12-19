package com.kshetrapal.coreapi.security;

import java.util.Set;

/**
 * Kshetrapal roles (Keycloak realm roles of the same names, mapped to Spring authorities {@code ROLE_<name>}) and
 * the authorization rules used in {@code @PreAuthorize}. This class is the single source of truth for the
 * endpoint authorization matrix (docs/06-security/04_authorization_matrix.md).
 */
public final class Roles {

    public static final String ADMIN = "ADMIN";
    public static final String LOAN_OFFICER = "LOAN_OFFICER";
    public static final String CREDIT_MANAGER = "CREDIT_MANAGER";
    public static final String RISK_ANALYST = "RISK_ANALYST";

    /** Only these realm roles become authorities; any other role in a token is ignored. */
    public static final Set<String> ALL = Set.of(ADMIN, LOAN_OFFICER, CREDIT_MANAGER, RISK_ANALYST);

    private static final String ANY_KSHETRAPAL_ROLE = "hasAnyRole('ADMIN','LOAN_OFFICER','CREDIT_MANAGER','RISK_ANALYST')";

    public static final String REGISTER_PARCEL = "hasAnyRole('LOAN_OFFICER','ADMIN')";
    public static final String VIEW_PARCEL = ANY_KSHETRAPAL_ROLE;
    public static final String CREATE_ASSESSMENT = "hasAnyRole('LOAN_OFFICER','ADMIN')";
    public static final String VIEW_ASSESSMENT = ANY_KSHETRAPAL_ROLE;
    public static final String LIST_ASSESSMENTS = ANY_KSHETRAPAL_ROLE;
    public static final String RECORD_DECISION = "hasAnyRole('LOAN_OFFICER','ADMIN')";
    public static final String REVIEW_DECISIONS = "hasAnyRole('CREDIT_MANAGER','ADMIN')";
    public static final String VIEW_MODEL_INFO = "hasAnyRole('RISK_ANALYST','CREDIT_MANAGER','ADMIN')";
    public static final String VIEW_AUDIT = "hasRole('ADMIN')";
    /** /me works for any valid token, so a user without Kshetrapal roles can see why access is denied. */
    public static final String VIEW_SELF = "isAuthenticated()";

    /** Tier-1 AI narrative: reading briefs and farmer-facing explanations. Any Kshetrapal role may use them. */
    public static final String USE_NARRATIVE = ANY_KSHETRAPAL_ROLE;
    /** Drafting officer comments / override justifications is restricted to those who can record decisions. */
    public static final String DRAFT_DECISION_NARRATIVE = "hasAnyRole('LOAN_OFFICER','ADMIN')";

    private Roles() {
    }
}
