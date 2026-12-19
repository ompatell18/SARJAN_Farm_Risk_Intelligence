package com.kshetrapal.coreapi.audit;

import java.util.List;

/**
 * Who is performing an action.
 *
 * @param id       stable identifier: the Keycloak subject ({@code sub}) of the validated token
 * @param username display name at the time of the action ({@code preferred_username}); may be null
 * @param roles    Kshetrapal roles held at the time of the action
 * @param verified true only when the identity comes from a validated access token
 */
public record CurrentActor(String id, String username, List<String> roles, boolean verified) {

    public CurrentActor {
        roles = roles == null ? List.of() : List.copyOf(roles);
    }

    /** Comma-separated roles for storage, e.g. "ADMIN,LOAN_OFFICER". */
    public String rolesAsString() {
        return String.join(",", roles);
    }
}
