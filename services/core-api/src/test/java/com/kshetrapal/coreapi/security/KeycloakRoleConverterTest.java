package com.kshetrapal.coreapi.security;

import static org.assertj.core.api.Assertions.assertThat;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;
import org.springframework.security.core.GrantedAuthority;
import org.springframework.security.oauth2.jwt.Jwt;

class KeycloakRoleConverterTest {

    private static Jwt jwt(Map<String, Object> claims) {
        Jwt.Builder b = Jwt.withTokenValue("t").header("alg", "RS256").subject("sub-1")
                .issuedAt(Instant.now()).expiresAt(Instant.now().plusSeconds(60));
        claims.forEach(b::claim);
        return b.build();
    }

    private static List<String> names(Jwt jwt) {
        return KeycloakRoleConverter.authorities(jwt).stream().map(GrantedAuthority::getAuthority).toList();
    }

    @Test
    void mapsOnlyKshetrapalRealmRoles() {
        Jwt jwt = jwt(Map.of("realm_access", Map.of("roles",
                List.of("LOAN_OFFICER", "offline_access", "default-roles-kshetrapal", "uma_authorization", "ADMIN"))));
        assertThat(names(jwt)).containsExactly("ROLE_ADMIN", "ROLE_LOAN_OFFICER");
    }

    @Test
    void ignoresClientRolesLookalikesAndMalformedClaims() {
        assertThat(names(jwt(Map.of("resource_access", Map.of("kshetrapal-backend", Map.of("roles", List.of("ADMIN"))))))).isEmpty();
        assertThat(names(jwt(Map.of("realm_access", Map.of("roles", List.of("admin", "ROLE_ADMIN", " ADMIN")))))).isEmpty();
        assertThat(names(jwt(Map.of("realm_access", "ADMIN")))).isEmpty();
        assertThat(names(jwt(Map.of("realm_access", Map.of("roles", "ADMIN"))))).isEmpty();
        assertThat(names(jwt(Map.of("roles", List.of("ADMIN"))))).as("top-level roles claim is not trusted").isEmpty();
    }

    @Test
    void principalNameIsTheSubjectNotTheUsername() {
        Jwt jwt = jwt(Map.of("preferred_username", "dev-officer", "realm_access", Map.of("roles", List.of("LOAN_OFFICER"))));
        assertThat(new KeycloakRoleConverter().convert(jwt).getName()).isEqualTo("sub-1");
    }
}
