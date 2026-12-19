package com.kshetrapal.coreapi.repository;

import com.kshetrapal.coreapi.entity.OfficerDecision;
import java.util.Collection;
import java.util.List;
import java.util.Optional;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

public interface OfficerDecisionRepository extends JpaRepository<OfficerDecision, Long>,
        JpaSpecificationExecutor<OfficerDecision> {

    Optional<OfficerDecision> findByAssessment_Id(Long assessmentId);

    boolean existsByAssessment_IdOrLoanApplication_Id(Long assessmentId, Long loanApplicationId);

    @Query("select d.assessment.id from OfficerDecision d where d.assessment.id in :ids")
    List<Long> findAssessmentIdsWithDecision(@Param("ids") Collection<Long> ids);

    /** Review listing: loads the assessment with each decision (one query, no N+1). */
    @Override
    @EntityGraph(attributePaths = "assessment")
    Page<OfficerDecision> findAll(Specification<OfficerDecision> spec, Pageable pageable);
}
