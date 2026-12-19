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
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.UUID;

/** Proposed loan terms for a parcel. Its status tracks the workflow, never a lending decision. */
@Entity
@Table(name = "loan_applications")
public class LoanApplication {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "application_id", nullable = false, unique = true, updatable = false)
    private UUID applicationId;

    @ManyToOne(fetch = FetchType.LAZY, optional = false)
    @JoinColumn(name = "parcel_ref", nullable = false, updatable = false)
    private Parcel parcel;

    @Column(name = "loan_amount_inr", nullable = false, precision = 14, scale = 2)
    private BigDecimal loanAmountInr;

    @Column(name = "scale_of_finance_inr_ha", precision = 12, scale = 2)
    private BigDecimal scaleOfFinanceInrHa;

    @Column(name = "loan_to_sof_ratio", precision = 8, scale = 4)
    private BigDecimal loanToSofRatio;

    @Column(name = "financed_crop", length = 20)
    private String financedCrop;

    @Column(name = "financed_season", nullable = false, length = 16)
    private String financedSeason;

    @Enumerated(EnumType.STRING)
    @Column(name = "status", nullable = false, length = 32)
    private ApplicationStatus status;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected LoanApplication() {
    }

    public LoanApplication(Parcel parcel, BigDecimal loanAmountInr, BigDecimal scaleOfFinanceInrHa,
                           BigDecimal loanToSofRatio, String financedCrop, String financedSeason) {
        this.applicationId = UUID.randomUUID();
        this.parcel = parcel;
        this.loanAmountInr = loanAmountInr;
        this.scaleOfFinanceInrHa = scaleOfFinanceInrHa;
        this.loanToSofRatio = loanToSofRatio;
        this.financedCrop = financedCrop;
        this.financedSeason = financedSeason;
    }

    @PrePersist
    void onCreate() {
        createdAt = updatedAt = Instant.now();
    }

    @PreUpdate
    void onUpdate() {
        updatedAt = Instant.now();
    }

    public Long getId() { return id; }
    public UUID getApplicationId() { return applicationId; }
    public Parcel getParcel() { return parcel; }
    public BigDecimal getLoanAmountInr() { return loanAmountInr; }
    public BigDecimal getScaleOfFinanceInrHa() { return scaleOfFinanceInrHa; }
    public BigDecimal getLoanToSofRatio() { return loanToSofRatio; }
    public String getFinancedCrop() { return financedCrop; }
    public String getFinancedSeason() { return financedSeason; }
    public ApplicationStatus getStatus() { return status; }
    public Instant getCreatedAt() { return createdAt; }

    public void setStatus(ApplicationStatus status) { this.status = status; }
}
