package com.kshetrapal.coreapi.controller;

import static org.hamcrest.Matchers.containsString;
import static org.hamcrest.Matchers.hasItem;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.dto.ParcelResponse;
import com.kshetrapal.coreapi.exception.ApiException;
import com.kshetrapal.coreapi.service.ParcelService;
import com.kshetrapal.coreapi.support.Fixtures;
import java.math.BigDecimal;
import java.time.Instant;
import java.util.List;
import com.kshetrapal.coreapi.support.DefaultAuth;
import com.kshetrapal.coreapi.support.SecuredSlice;
import org.junit.jupiter.api.Test;
import org.springframework.context.annotation.Import;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;

@WebMvcTest(ParcelController.class)
@SecuredSlice
@Import(DefaultAuth.Officer.class)
class ParcelControllerTest {

    @Autowired
    MockMvc mvc;

    @MockitoBean
    ParcelService service;

    @Test
    void registerReturns201() throws Exception {
        when(service.register(any())).thenReturn(new ParcelResponse("P-1", "EPSG:4326", "MULTIPOLYGON(...)",
                new ParcelResponse.Centroid(75.8005, 30.9005), new BigDecimal("1.1"), null,
                new ParcelResponse.Location("Punjab", "Ludhiana", null), "ALLUVIAL", Instant.now(), Instant.now()));
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"parcelId\":\"P-1\",\"boundaryWkt\":\"" + Fixtures.VALID_POLYGON + "\",\"soilType\":\"ALLUVIAL\"}"))
                .andExpect(status().isCreated())
                .andExpect(header().string("Location", "/api/v1/parcels/P-1"))
                .andExpect(jsonPath("$.crs").value("EPSG:4326"));
    }

    @Test
    void invalidFieldsAreRejected() throws Exception {
        String[] bodies = {
                "{\"boundaryWkt\":\"POLYGON((0 0,1 0,1 1,0 0))\"}",
                "{\"parcelId\":\"P-1\"}",
                "{\"parcelId\":\"../etc\",\"boundaryWkt\":\"x\"}",
                "{\"parcelId\":\"P-1\",\"boundaryWkt\":\"x\",\"soilType\":\"CLAY\"}",
                "{\"parcelId\":\"P-1\",\"boundaryWkt\":\"x\",\"recordedAreaHa\":-1}",
                "{\"parcelId\":\"P-1\",\"boundaryWkt\":\"x\",\"districtName\":\"<script>\"}"
        };
        for (String body : bodies) {
            mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON).content(body))
                    .andExpect(status().isBadRequest())
                    .andExpect(jsonPath("$.code").value("VALIDATION_FAILED"));
        }
        verify(service, never()).register(any());
    }

    @Test
    void invalidGeometryFromServiceIs422() throws Exception {
        when(service.register(any())).thenThrow(ApiException.unprocessable("INVALID_GEOMETRY",
                "Parcel boundary is invalid", List.of("Invalid polygon geometry: Self-intersection")));
        mvc.perform(post("/api/v1/parcels").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"parcelId\":\"P-1\",\"boundaryWkt\":\"POLYGON((0 0,1 1,1 0,0 1,0 0))\"}"))
                .andExpect(status().isUnprocessableContent())
                .andExpect(jsonPath("$.code").value("INVALID_GEOMETRY"))
                .andExpect(jsonPath("$.errors", hasItem(containsString("Self-intersection"))));
    }

    @Test
    void getValidatesPathAndReturns404() throws Exception {
        mvc.perform(get("/api/v1/parcels/{id}", "bad id!")).andExpect(status().isBadRequest());
        when(service.get("P-404")).thenThrow(ApiException.notFound("PARCEL_NOT_FOUND", "Parcel not found"));
        mvc.perform(get("/api/v1/parcels/P-404")).andExpect(status().isNotFound())
                .andExpect(jsonPath("$.code").value("PARCEL_NOT_FOUND"));
    }
}
