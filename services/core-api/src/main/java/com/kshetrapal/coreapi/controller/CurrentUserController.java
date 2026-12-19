package com.kshetrapal.coreapi.controller;

import com.kshetrapal.coreapi.audit.ActorProvider;
import com.kshetrapal.coreapi.audit.CurrentActor;
import com.kshetrapal.coreapi.dto.CurrentUserResponse;
import com.kshetrapal.coreapi.security.Roles;
import org.springframework.http.MediaType;
import org.springframework.security.access.prepost.PreAuthorize;
import org.springframework.security.core.annotation.AuthenticationPrincipal;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;

/** Who am I: the identity and Kshetrapal roles the API derived from the caller's token. */
@RestController
@RequestMapping(path = "/api/v1/me", produces = MediaType.APPLICATION_JSON_VALUE)
public class CurrentUserController {

    private final ActorProvider actors;

    public CurrentUserController(ActorProvider actors) {
        this.actors = actors;
    }

    @GetMapping
    @PreAuthorize(Roles.VIEW_SELF)
    public CurrentUserResponse me(@AuthenticationPrincipal Jwt jwt) {
        CurrentActor actor = actors.current();
        return new CurrentUserResponse(actor.id(), actor.username(), actor.roles(), jwt.getExpiresAt());
    }
}
