package com.kshetrapal.coreapi.entity;

import jakarta.persistence.Column;
import jakarta.persistence.Entity;
import jakarta.persistence.GeneratedValue;
import jakarta.persistence.GenerationType;
import jakarta.persistence.Id;
import jakarta.persistence.PrePersist;
import jakarta.persistence.PreUpdate;
import jakarta.persistence.Table;
import java.math.BigDecimal;
import java.time.Instant;
import org.locationtech.jts.geom.MultiPolygon;
import org.locationtech.jts.geom.Point;

/** A registered farm parcel. Geometry is EPSG:4326 (longitude/latitude). */
@Entity
@Table(name = "parcels")
public class Parcel {

    @Id
    @GeneratedValue(strategy = GenerationType.IDENTITY)
    private Long id;

    @Column(name = "parcel_id", nullable = false, unique = true, length = 64, updatable = false)
    private String parcelId;

    @Column(name = "boundary", nullable = false, columnDefinition = "geometry(MultiPolygon,4326)")
    private MultiPolygon boundary;

    @Column(name = "centroid", nullable = false, columnDefinition = "geometry(Point,4326)")
    private Point centroid;

    @Column(name = "geodesic_area_ha", nullable = false, precision = 12, scale = 4)
    private BigDecimal geodesicAreaHa;

    @Column(name = "recorded_area_ha", precision = 12, scale = 4)
    private BigDecimal recordedAreaHa;

    @Column(name = "state_name", length = 100)
    private String stateName;

    @Column(name = "district_name", length = 100)
    private String districtName;

    @Column(name = "village_name", length = 100)
    private String villageName;

    @Column(name = "soil_type", length = 20)
    private String soilType;

    @Column(name = "created_at", nullable = false, updatable = false)
    private Instant createdAt;

    @Column(name = "updated_at", nullable = false)
    private Instant updatedAt;

    protected Parcel() {
    }

    public Parcel(String parcelId, MultiPolygon boundary, Point centroid, BigDecimal geodesicAreaHa) {
        this.parcelId = parcelId;
        this.boundary = boundary;
        this.centroid = centroid;
        this.geodesicAreaHa = geodesicAreaHa;
    }

    @PrePersist
    void onCreate() {
        createdAt = updatedAt = Instant.now();
    }

    @PreUpdate
    void onUpdate() {
        updatedAt = Instant.now();
    }

    public Long getId() { return id; }
    public String getParcelId() { return parcelId; }
    public MultiPolygon getBoundary() { return boundary; }
    public Point getCentroid() { return centroid; }
    public BigDecimal getGeodesicAreaHa() { return geodesicAreaHa; }
    public BigDecimal getRecordedAreaHa() { return recordedAreaHa; }
    public String getStateName() { return stateName; }
    public String getDistrictName() { return districtName; }
    public String getVillageName() { return villageName; }
    public String getSoilType() { return soilType; }
    public Instant getCreatedAt() { return createdAt; }
    public Instant getUpdatedAt() { return updatedAt; }

    public void setBoundary(MultiPolygon boundary) { this.boundary = boundary; }
    public void setCentroid(Point centroid) { this.centroid = centroid; }
    public void setGeodesicAreaHa(BigDecimal geodesicAreaHa) { this.geodesicAreaHa = geodesicAreaHa; }
    public void setRecordedAreaHa(BigDecimal recordedAreaHa) { this.recordedAreaHa = recordedAreaHa; }
    public void setStateName(String stateName) { this.stateName = stateName; }
    public void setDistrictName(String districtName) { this.districtName = districtName; }
    public void setVillageName(String villageName) { this.villageName = villageName; }
    public void setSoilType(String soilType) { this.soilType = soilType; }
}
