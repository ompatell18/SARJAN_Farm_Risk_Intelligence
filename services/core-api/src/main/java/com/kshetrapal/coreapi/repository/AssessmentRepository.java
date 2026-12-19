package com.kshetrapal.coreapi.repository;

import com.kshetrapal.coreapi.entity.Assessment;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.domain.Specification;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.JpaSpecificationExecutor;

public interface AssessmentRepository extends JpaRepository<Assessment, Long>, JpaSpecificationExecutor<Assessment> {

    @EntityGraph(attributePaths = {"parcel", "loanApplication"})
    Optional<Assessment> findByAssessmentId(UUID assessmentId);

    @EntityGraph(attributePaths = {"parcel", "loanApplication"})
    Optional<Assessment> findByIdempotencyKey(String idempotencyKey);

    @Override
    @EntityGraph(attributePaths = {"parcel", "loanApplication"})
    Page<Assessment> findAll(Specification<Assessment> spec, Pageable pageable);
}
