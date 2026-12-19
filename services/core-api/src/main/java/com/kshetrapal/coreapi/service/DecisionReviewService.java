package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.config.ApiProperties;
import com.kshetrapal.coreapi.dto.DecisionResponse;
import com.kshetrapal.coreapi.dto.PageResponse;
import com.kshetrapal.coreapi.entity.OfficerDecision;
import com.kshetrapal.coreapi.entity.OfficerDecisionType;
import com.kshetrapal.coreapi.repository.OfficerDecisionRepository;
import jakarta.persistence.criteria.Predicate;
import java.time.Instant;
import java.util.ArrayList;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Sort;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Read-only review of recorded officer decisions for credit managers (no write path here). */
@Service
public class DecisionReviewService {

    private final OfficerDecisionRepository decisions;
    private final AssessmentMapper mapper;
    private final ApiProperties apiProps;

    public DecisionReviewService(OfficerDecisionRepository decisions, AssessmentMapper mapper, ApiProperties apiProps) {
        this.decisions = decisions;
        this.mapper = mapper;
        this.apiProps = apiProps;
    }

    @Transactional(readOnly = true)
    public PageResponse<DecisionResponse> list(String officerId, OfficerDecisionType decision, Boolean override,
                                               Instant from, Instant to, int page, Integer size) {
        Paging.checkRange(from, to);
        var pageable = Paging.of(apiProps, page, size, Sort.by(Sort.Order.desc("decidedAt"), Sort.Order.desc("id")));
        Specification<OfficerDecision> spec = (root, query, cb) -> {
            var p = new ArrayList<Predicate>();
            if (officerId != null) p.add(cb.equal(root.get("officerId"), officerId));
            if (decision != null) p.add(cb.equal(root.get("decision"), decision));
            if (override != null) p.add(cb.equal(root.get("override"), override));
            if (from != null) p.add(cb.greaterThanOrEqualTo(root.get("decidedAt"), from));
            if (to != null) p.add(cb.lessThan(root.get("decidedAt"), to));
            return cb.and(p.toArray(Predicate[]::new));
        };
        Page<OfficerDecision> result = decisions.findAll(spec, pageable);
        return PageResponse.of(result, result.getContent().stream().map(mapper::toDecision).toList());
    }
}
