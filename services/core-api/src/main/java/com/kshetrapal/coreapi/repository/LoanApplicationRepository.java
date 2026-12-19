package com.kshetrapal.coreapi.repository;

import com.kshetrapal.coreapi.entity.LoanApplication;
import java.util.Optional;
import java.util.UUID;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

public interface LoanApplicationRepository extends JpaRepository<LoanApplication, Long> {

    @EntityGraph(attributePaths = "parcel")
    Optional<LoanApplication> findByApplicationId(UUID applicationId);
}
