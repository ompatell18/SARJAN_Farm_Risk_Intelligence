package com.kshetrapal.coreapi.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.EnumType;
import jakarta.persistence.Enumerated;
import jakarta.persistence.FetchType;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.JoinColumn;
import jakarta.persistence.ManyToOne;
import jakarta.persistence.OneToOne;
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.time.Instant;
import java.util.UUID;

/**
 * A decision recorded by a human credit officer. Kshetrapal stores it; it never produces one. Since Phase 7 the
 * officer identity is the authenticated Keycloak subject, never a caller-supplied value.
 */
@Entity
@Table(name = "officer_decisions")
public class OfficerDecision {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "decision_id", nullable = false, unique = true, updatable = false)
    private UUID decisionId;

    @OneToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "assessment_ref", nullable = false, unique = true, updatable = false)
    private Assessment assessment;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "loan_application_ref", nullable = false, unique = true, updatable = false)
    private LoanApplication loanApplication;

    @Enumerated(EnumType.STRING)
    @Column(name = "decision", nullable = false, length = 32, updatable = false)
    private OfficerDecisionType decision;

    @Column(name = "is_override", nullable = false, updatable = false)
    private boolean override;

    @Column(name = "override_reason", length = 2000, updatable = false)
    private String overrideReason;

    @Column(name = "comments", nullable = false, length = 4000, updatable = false)
    private String comments;

    @Column(name = "officer_id", nullable = false, length = 128, updatable = false)
    private String officerId;

    @Column(name = "officer_username", length = 128, updatable = false)
    private String officerUsername;

    @Column(name = "officer_roles", length = 200, updatable = false)
    private String officerRoles;

    @Column(name = "officer_verified", nullable = false, updatable = false)
    private boolean officerVerified;

    @Column(name = "decided_at", nullable = false, updatable = false)
    private Instant decidedAt;

    protected OfficerDecision() {
    }

    public OfficerDecision(Assessment assessment, LoanApplication loanApplication, OfficerDecisionType decision,
                           boolean override, String overrideReason, String comments, String officerId,
                           String officerUsername, String officerRoles, boolean officerVerified) {
        this.decisionId = UUID.randomUUID();
        this.assessment = assessment;
        this.loanApplication = loanApplication;
        this.decision = decision;
        this.override = override;
        this.overrideReason = overrideReason;
        this.comments = comments;
        this.officerId = officerId;
        this.officerUsername = officerUsername;
        this.officerRoles = officerRoles;
        this.officerVerified = officerVerified;
    }

    @PrePersist
    void onCreate() {
        decidedAt = Instant.now();
    }

    public UUID getDecisionId() { return decisionId; }
    public Assessment getAssessment() { return assessment; }
    public OfficerDecisionType getDecision() { return decision; }
    public boolean isOverride() { return override; }
    public String getOverrideReason() { return overrideReason; }
    public String getComments() { return comments; }
    public String getOfficerId() { return officerId; }
    public String getOfficerUsername() { return officerUsername; }
    public String getOfficerRoles() { return officerRoles; }
    public boolean isOfficerVerified() { return officerVerified; }
    public LoanApplication getLoanApplication() { return loanApplication; }
    public Instant getDecidedAt() { return decidedAt; }
}
