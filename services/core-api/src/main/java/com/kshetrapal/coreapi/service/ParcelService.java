package com.kshetrapal.coreapi.service;

import com.kshetrapal.coreapi.audit.AuditOutcome;
import com.kshetrapal.coreapi.audit.AuditService;
import com.kshetrapal.coreapi.dto.ParcelResponse;
import com.kshetrapal.coreapi.dto.RegisterParcelRequest;
import com.kshetrapal.coreapi.entity.AuditEventType;
import com.kshetrapal.coreapi.entity.Parcel;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.repository.GeometryMeasurementRepository;
import com.kshetrapal.coreapi.repository.GeometryMeasurementRepository.Measurement;
import com.kshetrapal.coreapi.repository.ParcelRepository;
import java.math.BigDecimal;
import java.math.RoundingMode;
import java.util.LinkedHashMap;
import java.util.Map;
import org.locationtech.jts.geom.Coordinate;
import org.locationtech.jts.geom.Point;
import org.locationtech.jts.io.WKTWriter;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

/** Parcel registration (validated EPSG:4326 geometry) and retrieval. */
@Service
public class ParcelService {

    private static final Logger log = LoggerFactory.getLogger(ParcelService.class);

    private final ParcelRepository parcels;
    private final GeometryValidator validator;
    private final GeometryMeasurementRepository measurements;
    private final AuditService audit;

    public ParcelService(ParcelRepository parcels, GeometryValidator validator,
                         GeometryMeasurementRepository measurements, AuditService audit) {
        this.parcels = parcels;
        this.validator = validator;
        this.measurements = measurements;
        this.audit = audit;
    }

    /**
     * Registers a new parcel. Parcel ids are immutable and unique: registering an existing id is a 409
     * conflict (no silent overwrite of a boundary that assessments may already reference).
     */
    @Transactional
    public ParcelResponse register(RegisterParcelRequest req) {
        if (parcels.existsByParcelId(req.parcelId())) {
            throw ApiException.conflict("PARCEL_ALREADY_EXISTS", "A parcel with this parcelId is already registered");
        }
        GeometryValidator.ValidGeometry geom = validator.validate(req.boundaryWkt());
        Measurement m = measurements.measure(geom.wkt());
        if (!m.valid()) {   // second opinion from PostGIS (GEOS); must agree before storing
            throw GeometryValidator.invalid("PostGIS rejected the geometry: " + m.validityReason());
        }
        validator.checkArea(m.geodesicAreaHa());

        Point centroid = validator.factory().createPoint(new Coordinate(m.centroidLon(), m.centroidLat()));
        centroid.setSRID(GeometryValidator.SRID);
        Parcel parcel = new Parcel(req.parcelId(), geom.geometry(), centroid,
                BigDecimal.valueOf(m.geodesicAreaHa()).setScale(4, RoundingMode.HALF_EVEN));
        parcel.setRecordedAreaHa(req.recordedAreaHa());
        parcel.setStateName(trim(req.stateName()));
        parcel.setDistrictName(trim(req.districtName()));
        parcel.setVillageName(trim(req.villageName()));
        parcel.setSoilType(req.soilType());
        parcels.saveAndFlush(parcel);

        Map<String, Object> details = new LinkedHashMap<>();
        details.put("parcelId", parcel.getParcelId());
        details.put("geodesicAreaHa", parcel.getGeodesicAreaHa());
        audit.record(AuditEventType.PARCEL_REGISTERED, "PARCEL", parcel.getParcelId(), AuditOutcome.SUCCESS, details);
        log.info("parcel registered parcelRef={}", LogSafe.ref(parcel.getParcelId()));
        return toResponse(parcel);
    }

    /**
     * Updates an existing parcel's boundary and farm details in-place for the same parcelId.
     */
    @Transactional
    public ParcelResponse update(String parcelId, RegisterParcelRequest req) {
        if (!parcelId.equals(req.parcelId())) {
            throw ApiException.unprocessable("PARCEL_ID_MISMATCH",
                    "Path parcelId must match request body parcelId", java.util.List.of());
        }
        Parcel parcel = parcels.findByParcelId(parcelId)
                .orElseThrow(() -> ApiException.notFound("PARCEL_NOT_FOUND", "Parcel not found"));

        GeometryValidator.ValidGeometry geom = validator.validate(req.boundaryWkt());
        Measurement m = measurements.measure(geom.wkt());
        if (!m.valid()) {
            throw GeometryValidator.invalid("PostGIS rejected the geometry: " + m.validityReason());
        }
        validator.checkArea(m.geodesicAreaHa());

        Point centroid = validator.factory().createPoint(new Coordinate(m.centroidLon(), m.centroidLat()));
        centroid.setSRID(GeometryValidator.SRID);
        parcel.setBoundary(geom.geometry());
        parcel.setCentroid(centroid);
        parcel.setGeodesicAreaHa(BigDecimal.valueOf(m.geodesicAreaHa()).setScale(4, RoundingMode.HALF_EVEN));
        parcel.setRecordedAreaHa(req.recordedAreaHa());
        parcel.setStateName(trim(req.stateName()));
        parcel.setDistrictName(trim(req.districtName()));
        parcel.setVillageName(trim(req.villageName()));
        parcel.setSoilType(req.soilType());
        parcels.saveAndFlush(parcel);

        Map<String, Object> details = new LinkedHashMap<>();
        details.put("parcelId", parcel.getParcelId());
        details.put("geodesicAreaHa", parcel.getGeodesicAreaHa());
        details.put("updated", true);
        audit.record(AuditEventType.PARCEL_REGISTERED, "PARCEL", parcel.getParcelId(), AuditOutcome.SUCCESS, details);
        log.info("parcel updated parcelRef={}", LogSafe.ref(parcel.getParcelId()));
        return toResponse(parcel);
    }

    @Transactional(readOnly = true)
    public ParcelResponse get(String parcelId) {
        return parcels.findByParcelId(parcelId).map(ParcelService::toResponse)
                .orElseThrow(() -> ApiException.notFound("PARCEL_NOT_FOUND", "Parcel not found"));
    }

    static ParcelResponse toResponse(Parcel p) {
        return new ParcelResponse(p.getParcelId(), "EPSG:4326", new WKTWriter(2).write(p.getBoundary()),
                new ParcelResponse.Centroid(p.getCentroid().getX(), p.getCentroid().getY()),
                p.getGeodesicAreaHa(), p.getRecordedAreaHa(),
                new ParcelResponse.Location(p.getStateName(), p.getDistrictName(), p.getVillageName()),
                p.getSoilType(), p.getCreatedAt(), p.getUpdatedAt());
    }

    private static String trim(String s) {
        return s == null || s.isBlank() ? null : s.strip();
    }
}
