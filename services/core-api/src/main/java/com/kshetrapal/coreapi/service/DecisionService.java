package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.audit.ActorProvider;
import com.kshetrapal.coreapi.audit.AuditOutcome;
import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.audit.CurrentActor;
import com.kshetrapal.coreapi.dto.DecisionResponse;
import com.kshetrapal.coreapi.dto.RecordDecisionRequest;
import com.kshetrapal.coreapi.entity.ApplicationStatus;
import com.kshetrapal.coreapi.entity.Assessment;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.entity.LoanApplication;
import com.kshetrapal.coreapi.entity.OfficerDecision;
import com.kshetrapal.coreapi.entity.OfficerDecisionType;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.repository.AssessmentRepository;
import com.kshetrapal.coreapi.repository.LoanApplicationRepository;
import com.kshetrapal.coreapi.repository.OfficerDecisionRepository;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.dao.DataIntegrityViolationException;
import org.springframework.http.HttpStatus;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/**
 * Records a credit officer's decision. Kshetrapal never makes the decision: it only stores what the officer
 * chose, flags it as an override when it goes against the assessment, and requires a reason for overrides.
 */
@Service
public class DecisionService {

    private static final Logger log = LoggerFactory.getLogger(DecisionService.class);

    private final AssessmentRepository assessments;
    private final LoanApplicationRepository applications;
    private final OfficerDecisionRepository decisions;
    private final AuditService audit;
    private final ActorProvider actors;
    private final AssessmentMapper mapper;

    public DecisionService(AssessmentRepository assessments, LoanApplicationRepository applications,
                           OfficerDecisionRepository decisions, AuditService audit, ActorProvider actors,
                           AssessmentMapper mapper) {
        this.assessments = assessments;
        this.applications = applications;
        this.decisions = decisions;
        this.audit = audit;
        this.actors = actors;
        this.mapper = mapper;
    }

    /**
     * An override is a decision that contradicts the assessment: approving a High-risk assessment,
     * rejecting a Low-risk one, or approving / rejecting when no score was available (partial assessment).
     */
    public static boolean isOverride(AssessmentStatus status, String riskBand, OfficerDecisionType decision) {
        boolean finalDecision = decision == OfficerDecisionType.APPROVE || decision == OfficerDecisionType.REJECT;
        if (!finalDecision) {
            return false;
        }
        if (status != AssessmentStatus.COMPLETED) {
            return true;
        }
        return (decision == OfficerDecisionType.APPROVE && "High".equals(riskBand))
                || (decision == OfficerDecisionType.REJECT && "Low".equals(riskBand));
    }

    @Transactional
    public DecisionResponse record(UUID assessmentId, RecordDecisionRequest req) {
        CurrentActor actor = actors.current();
        if (req.officerId() != null && !req.officerId().equals(actor.id()) && !req.officerId().equals(actor.username())) {
            Map<String, Object> denied = new LinkedHashMap<>();
            denied.put("reason", "OFFICER_IDENTITY_MISMATCH");
            denied.put("claimedOfficerId", req.officerId());
            audit.recordStandalone(AuditEventType.ACCESS_DENIED, "ASSESSMENT", assessmentId.toString(),
                    AuditOutcome.DENIED, denied);
            log.warn("officer identity mismatch on decision assessmentId={}", assessmentId);
            throw new ApiException(HttpStatus.FORBIDDEN, "OFFICER_IDENTITY_MISMATCH",
                    "officerId does not match the authenticated user; the officer is taken from the access token");
        }
        Assessment a = assessments.findByAssessmentId(assessmentId)
                .orElseThrow(() -> ApiException.notFound("ASSESSMENT_NOT_FOUND", "Assessment not found"));
        if (a.getStatus() == AssessmentStatus.FAILED) {
            throw ApiException.conflict("ASSESSMENT_NOT_DECIDABLE",
                    "A failed assessment cannot carry a decision; fix the input and re-assess first");
        }
        if (a.getLoanApplication() == null) {
            throw ApiException.conflict("ASSESSMENT_NOT_DECIDABLE", "The assessment has no loan application");
        }
        LoanApplication app = applications.findById(a.getLoanApplication().getId()).orElseThrow();
        if (decisions.existsByAssessment_IdOrLoanApplication_Id(a.getId(), app.getId())) {
            throw ApiException.conflict("DECISION_ALREADY_RECORDED",
                    "A decision is already recorded for this assessment or its loan application");
        }

        boolean override = isOverride(a.getStatus(), a.getRiskBand(), req.decision());
        String reason = req.overrideReason() == null || req.overrideReason().isBlank() ? null : req.overrideReason().strip();
        if (override && reason == null) {
            throw ApiException.unprocessable("OVERRIDE_REASON_REQUIRED",
                    "This decision overrides the assessment and needs an override reason",
                    List.of("overrideReason: required when " + req.decision() + " is recorded on "
                            + (a.getStatus() == AssessmentStatus.COMPLETED ? a.getRiskBand() + " risk" : "an assessment without a score")));
        }

        OfficerDecision d = new OfficerDecision(a, app, req.decision(), override, reason, req.comments().strip(),
                actor.id(), actor.username(), actor.rolesAsString(), actor.verified());
        try {
            decisions.saveAndFlush(d);
        } catch (DataIntegrityViolationException e) {   // concurrent decision on the same assessment / application
            throw ApiException.conflict("DECISION_ALREADY_RECORDED",
                    "A decision is already recorded for this assessment or its loan application");
        }
        app.setStatus(ApplicationStatus.DECISION_RECORDED);

        Map<String, Object> details = new LinkedHashMap<>();
        details.put("assessmentId", assessmentId.toString());
        details.put("applicationId", app.getApplicationId().toString());
        details.put("decision", req.decision().name());
        details.put("override", override);
        details.put("assessmentStatus", a.getStatus().name());
        details.put("riskBand", a.getRiskBand());
        details.put("decisionId", d.getDecisionId().toString());
        audit.record(AuditEventType.OFFICER_DECISION_RECORDED, "ASSESSMENT", assessmentId.toString(),
                AuditOutcome.SUCCESS, details);
        log.info("officer decision recorded assessmentId={} decision={} override={}", assessmentId, req.decision(), override);
        return mapper.toDecision(d);
    }
}
