package com.sarjan.coreapi.repository;

import com.sarjan.coreapi.entity.Parcel;
import java.util.Optional;
import org.springframework.data.jpa.repository.JpaRepository;

public interface ParcelRepository extends JpaRepository<Parcel, Long> {

    Optional<Parcel> findByParcelId(String parcelId);

    boolean existsByParcelId(String parcelId);
}
