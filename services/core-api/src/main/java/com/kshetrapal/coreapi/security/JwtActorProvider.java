package com.kshetrapal.coreapi.security;

import com.kshetrapal.coreapi.audit.ActorProvider;
import com.kshetrapal.coreapi.audit.CurrentActor;
import org.springframework.security.core.Authentication;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.core.context.SecurityContextHolder;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.server.resource.authentication.JwtAuthenticationToken;
import org.springframework.stereotype.Component;

/**
 * The acting user, taken only from the validated JWT in the security context: {@code sub} (Keycloak user id) as
 * the identity, {@code preferred_username} for display, Kshetrapal roles from the granted authorities. There is no
 * fallback identity: business actions without an authenticated user fail instead of being mis-attributed.
 */
@Component
public class JwtActorProvider implements ActorProvider {

    @Override
    public CurrentActor current() {
        Authentication auth = SecurityContextHolder.getContext().getAuthentication();
        if (!(auth instanceof JwtAuthenticationToken token) || !auth.isAuthenticated()) {
            throw new IllegalStateException("No authenticated user in the security context");
        }
        Jwt jwt = token.getToken();
        var roles = token.getAuthorities().stream()
                .map(GrantedAuthority::getAuthority)
                .filter(a -> a != null && a.startsWith("ROLE_"))
                .map(a -> a.substring(5))
                .filter(Roles.ALL::contains)
                .sorted().toList();
        return new CurrentActor(jwt.getSubject(), jwt.getClaimAsString("preferred_username"), roles, true);
    }
}
