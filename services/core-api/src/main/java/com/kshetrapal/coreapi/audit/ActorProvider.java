package com.kshetrapal.coreapi.audit;

/**
 * Resolves the acting user. Implemented by {@code security.JwtActorProvider} from the validated Keycloak token
 * (Phase 7). Replaced the Phase 6 placeholder that attributed every action to "unauthenticated".
 */
public interface ActorProvider {

    CurrentActor current();
}
