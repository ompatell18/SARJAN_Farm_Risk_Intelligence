package com.kshetrapal.coreapi.controller;

import com.kshetrapal.coreapi.dto.ParcelResponse;
import com.kshetrapal.coreapi.dto.Patterns;
import com.kshetrapal.coreapi.dto.RegisterParcelRequest;
import com.kshetrapal.coreapi.service.ParcelService;
import jakarta.validation.Valid;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;
import java.net.URI;
import org.springframework.security.access.prepost.PreAuthorize;
import com.kshetrapal.coreapi.security.Roles;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.PutMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Parcel registration and retrieval. Requires a Keycloak access token; roles per {@link Roles}. */
@RestController
@RequestMapping(path = "/api/v1/parcels", produces = MediaType.APPLICATION_JSON_VALUE)
public class ParcelController {

    private final ParcelService service;

    public ParcelController(ParcelService service) {
        this.service = service;
    }

    @PostMapping(consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.REGISTER_PARCEL)
    public ResponseEntity<ParcelResponse> register(@Valid @RequestBody RegisterParcelRequest request) {
        ParcelResponse created = service.register(request);
        return ResponseEntity.created(URI.create("/api/v1/parcels/" + created.parcelId())).body(created);
    }

    @GetMapping("/{parcelId}")
    @PreAuthorize(Roles.VIEW_PARCEL)
    public ParcelResponse get(@PathVariable @Size(max = 64) @Pattern(regexp = Patterns.PARCEL_ID) String parcelId) {
        return service.get(parcelId);
    }

    @PutMapping(path = "/{parcelId}", consumes = MediaType.APPLICATION_JSON_VALUE)
    @PreAuthorize(Roles.REGISTER_PARCEL)
    public ParcelResponse update(@PathVariable @Size(max = 64) @Pattern(regexp = Patterns.PARCEL_ID) String parcelId,
                                 @Valid @RequestBody RegisterParcelRequest request) {
        return service.update(parcelId, request);
    }
}
