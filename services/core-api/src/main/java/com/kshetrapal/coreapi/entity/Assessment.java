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
import jakarta.persistence.PrePersist;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;
import org.hibernate.annotations.ColumnTransformer;

/**
 * A stored engine assessment. Risk fields are populated only for COMPLETED assessments (also enforced
 * by a database constraint). {@code engineResponse} holds the complete, unmodified engine JSON.
 */
@Entity
@Table(name = "assessments")
public class Assessment {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "assessment_id", nullable = false, unique = true, updatable = false)
    private UUID assessmentId;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "loan_application_ref", updatable = false)
    private LoanApplication loanApplication;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "parcel_ref", nullable = false, updatable = false)
    private Parcel parcel;

    @Enumerated(EnumType.STRING)
    @Column(name = "status", nullable = false, length = 24, updatable = false)
    private AssessmentStatus status;

    @Column(name = "error_code", length = 64, updatable = false)
    private String errorCode;

    @Column(name = "risk_probability", precision = 9, scale = 6, updatable = false)
    private BigDecimal riskProbability;

    @Column(name = "risk_score", updatable = false)
    private Short riskScore;

    @Column(name = "risk_band", length = 8, updatable = false)
    private String riskBand;

    @Column(name = "model_version", length = 64, updatable = false)
    private String modelVersion;

    @Column(name = "uses_synthetic_data", updatable = false)
    private Boolean usesSyntheticData;

    @Column(name = "engine_assessment_id", nullable = false, length = 64, updatable = false)
    private String engineAssessmentId;

    @ColumnTransformer(write = "?::jsonb")
    @Column(name = "engine_response", nullable = false, columnDefinition = "jsonb", updatable = false)
    private String engineResponse;

    @Column(name = "idempotency_key", length = 128, updatable = false)
    private String idempotencyKey;

    @Column(name = "request_fingerprint", length = 64, updatable = false)
    private String requestFingerprint;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    protected Assessment() {
    }

    public Assessment(Parcel parcel, LoanApplication loanApplication, AssessmentStatus status, String errorCode,
                      BigDecimal riskProbability, Short riskScore, String riskBand, String modelVersion,
                      Boolean usesSyntheticData, String engineAssessmentId, String engineResponse) {
        this.assessmentId = UUID.randomUUID();
        this.parcel = parcel;
        this.loanApplication = loanApplication;
        this.status = status;
        this.errorCode = errorCode;
        this.riskProbability = riskProbability;
        this.riskScore = riskScore;
        this.riskBand = riskBand;
        this.modelVersion = modelVersion;
        this.usesSyntheticData = usesSyntheticData;
        this.engineAssessmentId = engineAssessmentId;
        this.engineResponse = engineResponse;
    }

    public void setIdempotency(String key, String fingerprint) {
        this.idempotencyKey = key;
        this.requestFingerprint = fingerprint;
    }

    @PrePersist
    void onCreate() {
        createdAt = Instant.now();
    }

    public Long getId() { return id; }
    public UUID getAssessmentId() { return assessmentId; }
    public LoanApplication getLoanApplication() { return loanApplication; }
    public Parcel getParcel() { return parcel; }
    public AssessmentStatus getStatus() { return status; }
    public String getErrorCode() { return errorCode; }
    public BigDecimal getRiskProbability() { return riskProbability; }
    public Short getRiskScore() { return riskScore; }
    public String getRiskBand() { return riskBand; }
    public String getModelVersion() { return modelVersion; }
    public Boolean getUsesSyntheticData() { return usesSyntheticData; }
    public String getEngineAssessmentId() { return engineAssessmentId; }
    public String getEngineResponse() { return engineResponse; }
    public String getIdempotencyKey() { return idempotencyKey; }
    public String getRequestFingerprint() { return requestFingerprint; }
    public Instant getCreatedAt() { return createdAt; }
}
