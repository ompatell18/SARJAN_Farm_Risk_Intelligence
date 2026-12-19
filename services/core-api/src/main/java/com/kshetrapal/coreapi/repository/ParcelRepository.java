package com.kshetrapal.coreapi.repository;

import com.kshetrapal.coreapi.entity.Parcel;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ParcelRepository extends JpaRepository<Parcel, Long> {

    Optional<Parcel> findByParcelId(String parcelId);

    boolean existsByParcelId(String parcelId);
}
