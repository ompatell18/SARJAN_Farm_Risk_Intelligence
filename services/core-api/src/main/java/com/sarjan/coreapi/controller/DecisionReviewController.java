package com.sarjan.coreapi.controller;

import com.sarjan.coreapi.dto.DecisionResponse;
import com.sarjan.coreapi.dto.PageResponse;
import com.sarjan.coreapi.dto.Patterns;
import com.sarjan.coreapi.entity.OfficerDecisionType;
import com.sarjan.coreapi.security.Roles;
import com.sarjan.coreapi.service.DecisionReviewService;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.time.Instant;
import org.springframework.format.annotation.DateTimeFormat;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

/** Credit-manager review of officer decisions (read-only). */
@RestController
@RequestMapping(path = "/api/v1/decisions", produces = MediaType.APPLICATION_JSON_VALUE)
public class DecisionReviewController {

    private final DecisionReviewService service;

    public DecisionReviewController(DecisionReviewService service) {
        this.service = service;
    }

    @GetMapping
    @PreAuthorize(Roles.REVIEW_DECISIONS)
    public PageResponse<DecisionResponse> list(
            @RequestParam(required = false) @Size(max = 128) @Pattern(regexp = Patterns.OFFICER_ID) String officerId,
            @RequestParam(required = false) OfficerDecisionType decision,
            @RequestParam(required = false) Boolean override,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant from,
            @RequestParam(required = false) @DateTimeFormat(iso = DateTimeFormat.ISO.DATE_TIME) Instant to,
            @RequestParam(defaultValue = "0") int page,
            @RequestParam(required = false) Integer size) {
        return service.list(officerId, decision, override, from, to, page, size);
    }
}
