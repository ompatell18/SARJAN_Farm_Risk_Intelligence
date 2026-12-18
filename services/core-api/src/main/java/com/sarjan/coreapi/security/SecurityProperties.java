package com.sarjan.coreapi.security;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.time.Duration;
import java.util.List;
import org.springframework.boot.context.properties.ConfigurationProperties;
import org.springframework.validation.annotation.Validated;

/**
 * Token validation and CORS settings ({@code sarjan.security.*}, from {@code SARJAN_SECURITY_*} /
 * {@code SARJAN_CORS_ALLOWED_ORIGINS}).
 *
 * @param issuerUri          exact expected {@code iss} claim, e.g. {@code http://localhost:8180/realms/sarjan}
 * @param jwkSetUri          signing-key endpoint; blank means {@code <issuerUri>/protocol/openid-connect/certs}
 * @param audience           value that must appear in the token's {@code aud} claim
 * @param clockSkew          tolerance for {@code exp} / {@code nbf}
 * @param corsAllowedOrigins exact browser origins allowed to call the API (empty: no cross-origin access)
 */
@Validated
@ConfigurationProperties("sarjan.security")
public record SecurityProperties(
        @NotBlank String issuerUri,
        String jwkSetUri,
        @NotBlank String audience,
        @NotNull Duration clockSkew,
        List<String> corsAllowedOrigins) {

    public String effectiveJwkSetUri() {
        if (jwkSetUri != null && !jwkSetUri.isBlank()) {
            return jwkSetUri;
        }
        return issuerUri.replaceAll("/+$", "") + "/protocol/openid-connect/certs";
    }

    public List<String> allowedOrigins() {
        return corsAllowedOrigins == null ? List.of()
                : corsAllowedOrigins.stream().map(String::strip).filter(o -> !o.isEmpty()).toList();
    }
}
