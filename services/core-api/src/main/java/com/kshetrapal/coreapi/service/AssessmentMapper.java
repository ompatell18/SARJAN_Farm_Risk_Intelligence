package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.dto.AssessmentResponse;
import com.kshetrapal.coreapi.dto.AssessmentSummary;
import com.kshetrapal.coreapi.dto.DecisionResponse;
import com.kshetrapal.coreapi.dto.RiskSummary;
import com.kshetrapal.coreapi.entity.Assessment;
import com.kshetrapal.coreapi.entity.AssessmentStatus;
import com.kshetrapal.coreapi.entity.OfficerDecision;
import java.util.List;
import java.util.UUID;
import org.springframework.stereotype.Component;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.ObjectMapper;
import tools.jackson.databind.node.ObjectNode;

/** Entity to DTO mapping. Entities never leave the service layer. */
@Component
public class AssessmentMapper {

    /** Engine bookkeeping fields that mean nothing to backend consumers (the database keeps them). */
    static final List<String> ENGINE_INTERNAL_FIELDS = List.of("assessment_id", "storage", "processing_ms");

    private final ObjectMapper mapper;

    public AssessmentMapper(ObjectMapper mapper) {
        this.mapper = mapper;
    }

    public AssessmentResponse toResponse(Assessment a, OfficerDecision decision) {
        JsonNode stored = mapper.readTree(a.getEngineResponse());
        ObjectNode result = ((ObjectNode) stored).deepCopy();
        ENGINE_INTERNAL_FIELDS.forEach(result::remove);
        JsonNode disclaimers = stored.path("disclaimers");
        return new AssessmentResponse(a.getAssessmentId(), applicationId(a), a.getParcel().getParcelId(),
                a.getStatus().name(), a.getErrorCode(), risk(a), a.getUsesSyntheticData(), true,
                AssessmentResponse.NOTICE, disclaimers.isMissingNode() ? null : disclaimers,
                decision == null ? null : toDecision(decision), a.getCreatedAt(), result);
    }

    public AssessmentSummary toSummary(Assessment a, boolean hasDecision) {
        return new AssessmentSummary(a.getAssessmentId(), applicationId(a), a.getParcel().getParcelId(),
                a.getStatus().name(), a.getErrorCode(), risk(a), a.getUsesSyntheticData(), hasDecision,
                a.getCreatedAt());
    }

    public DecisionResponse toDecision(OfficerDecision d) {
        return new DecisionResponse(d.getDecisionId(), d.getAssessment().getAssessmentId(), d.getDecision().name(),
                d.isOverride(), d.getOverrideReason(), d.getComments(), d.getOfficerId(), d.getOfficerUsername(),
                splitRoles(d.getOfficerRoles()), d.isOfficerVerified(), d.getDecidedAt());
    }

    /** Risk is exposed only for COMPLETED assessments, never derived or defaulted otherwise. */
    static RiskSummary risk(Assessment a) {
        if (a.getStatus() != AssessmentStatus.COMPLETED || a.getRiskScore() == null) {
            return null;
        }
        return new RiskSummary(a.getRiskProbability(), a.getRiskScore(), a.getRiskBand(), a.getModelVersion());
    }

    public static List<String> splitRoles(String roles) {
        return roles == null || roles.isBlank() ? List.of() : List.of(roles.split(","));
    }

    private static UUID applicationId(Assessment a) {
        return a.getLoanApplication() == null ? null : a.getLoanApplication().getApplicationId();
    }
}
