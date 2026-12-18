package com.sarjan.coreapi.repository;

import com.sarjan.coreapi.entity.LoanApplication;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

public interface LoanApplicationRepository extends JpaRepository<LoanApplication, Long> {

    @EntityGraph(attributePaths = "parcel")
    Optional<LoanApplication> findByApplicationId(UUID applicationId);
}
