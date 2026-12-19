package com.kshetrapal.coreapi.dto;

import com.kshetrapal.coreapi.entity.OfficerDecisionType;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

/**
 * An officer's decision on an assessment. The officer is the authenticated user (token subject).
 *
 * <p>{@code officerId} is optional and deprecated: it is never used as identity. If sent, it must equal the
 * caller's Keycloak subject or username, otherwise the request is refused (403 OFFICER_IDENTITY_MISMATCH).
 */
public record RecordDecisionRequest(
        @Size(max = 128) @Pattern(regexp = Patterns.OFFICER_ID, message = "contains unsupported characters")
        String officerId,

        @NotNull
        OfficerDecisionType decision,

        @NotBlank @Size(max = 4000)
        String comments,

        @Size(max = 2000)
        String overrideReason) {
}
