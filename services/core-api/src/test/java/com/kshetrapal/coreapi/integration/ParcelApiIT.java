package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.hamcrest.Matchers.closeTo;
import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.hasItem;
import static org.hamcrest.Matchers.startsWith;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import org.junit.jupiter.api.Test;
import org.springframework.http.MediaType;

class ParcelApiIT extends IntegrationTestBase {

    @Test
    void registerStoresValidatedGeometryWithGeodesicAreaAndAudit() throws Exception {
        String id = uniqueParcelId();
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(id, polygon(0.01))))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.parcelId").value(id))
                .andExpect(jsonPath("$.crs").value("EPSG:4326"))
                .andExpect(jsonPath("$.boundaryWkt", startsWith("MULTIPOLYGON")))
                // 0.001 deg x 0.001 deg at 30.9 N is about 95.5 m x 110.9 m, i.e. ~1.06 ha
                .andExpect(jsonPath("$.geodesicAreaHa", closeTo(1.06, 0.03)))
                .andExpect(jsonPath("$.centroid.lon", closeTo(75.8105, 1e-6)))
                .andExpect(jsonPath("$.location.districtName").value("Ludhiana"));

        mvc.perform(get("/api/v1/parcels/" + id)).andExpect(status().isOk())
                .andExpect(jsonPath("$.soilType").value("ALLUVIAL"));

        assertThat(jdbc.sql("SELECT ST_GeometryType(boundary) || ':' || ST_SRID(boundary) FROM parcels WHERE parcel_id = :id")
                .param("id", id).query(String.class).single()).isEqualTo("ST_MultiPolygon:4326");
        assertThat(jdbc.sql("SELECT count(*) FROM audit_events WHERE event_type = 'PARCEL_REGISTERED' AND entity_id = :id")
                .param("id", id).query(Long.class).single()).isEqualTo(1);
    }

    @Test
    void duplicateParcelIdIsConflict() throws Exception {
        String id = uniqueParcelId();
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(id, polygon(0.02))))
                .andExpect(status().isCreated());
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(id, polygon(0.03))))
                .andExpect(status().isConflict())
                .andExpect(jsonPath("$.code").value("PARCEL_ALREADY_EXISTS"));
    }

    @Test
    void invalidAndImplausibleGeometryIsNotStored() throws Exception {
        String bowtie = "POLYGON((75.80 30.90, 75.801 30.901, 75.801 30.90, 75.80 30.901, 75.80 30.90))";
        String tiny = "POLYGON((75.80 30.90, 75.80001 30.90, 75.80001 30.90001, 75.80 30.90))";
        String huge = "POLYGON((75.80 30.90, 75.82 30.90, 75.82 30.92, 75.80 30.92, 75.80 30.90))";   // ~4 km^2
        for (String wkt : new String[]{bowtie, tiny, huge}) {
            String id = uniqueParcelId();
            mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(id, wkt)))
                    .andExpect(status().isUnprocessableContent())
                    .andExpect(jsonPath("$.code").value("INVALID_GEOMETRY"));
            assertThat(jdbc.sql("SELECT count(*) FROM parcels WHERE parcel_id = :id").param("id", id)
                    .query(Long.class).single()).isZero();
        }
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(parcelJson(uniqueParcelId(), huge)))
                .andExpect(jsonPath("$.errors", hasItem(containsString("Unrealistic parcel area"))));
    }

    @Test
    void unknownParcelIs404() throws Exception {
        mvc.perform(get("/api/v1/parcels/DOES-NOT-EXIST")).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PARCEL_NOT_FOUND"));
    }
}
