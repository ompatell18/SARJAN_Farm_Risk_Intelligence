package com.kshetrapal.coreapi.security;

import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Objects;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.data.redis.core.StringRedisTemplate;
import org.springframework.http.HttpMethod;
import org.springframework.http.client.SimpleClientHttpRequestFactory;
import org.springframework.security.config.annotation.method.configuration.EnableMethodSecurity;
import org.springframework.security.config.annotation.web.builders.HttpSecurity;
import org.springframework.security.config.annotation.web.configuration.EnableWebSecurity;
import org.springframework.security.config.annotation.web.configurers.AbstractHttpConfigurer;
import org.springframework.security.config.http.SessionCreationPolicy;
import org.springframework.security.oauth2.core.DelegatingOAuth2TokenValidator;
import org.springframework.security.oauth2.core.OAuth2TokenValidator;
import org.springframework.security.oauth2.jose.jws.SignatureAlgorithm;
import org.springframework.security.oauth2.jwt.Jwt;
import org.springframework.security.oauth2.jwt.JwtClaimNames;
import org.springframework.security.oauth2.jwt.JwtClaimValidator;
import org.springframework.security.oauth2.jwt.JwtDecoder;
import org.springframework.security.oauth2.jwt.JwtIssuerValidator;
import org.springframework.security.oauth2.jwt.JwtTimestampValidator;
import org.springframework.security.oauth2.jwt.NimbusJwtDecoder;
import org.springframework.security.oauth2.server.resource.web.authentication.BearerTokenAuthenticationFilter;
import org.springframework.security.web.SecurityFilterChain;
import org.springframework.web.client.RestTemplate;
import org.springframework.web.cors.CorsConfiguration;
import org.springframework.web.cors.CorsConfigurationSource;
import org.springframework.web.cors.UrlBasedCorsConfigurationSource;
import jakarta.servlet.DispatcherType;

/**
 * OAuth 2.0 resource server: every {@code /api/v1/**} request needs a valid Keycloak access token; role rules
 * are enforced per endpoint with {@code @PreAuthorize} (see {@link Roles}). Stateless (no session, no cookies),
 * so CSRF protection is not applicable and is disabled. Identity comes only from the validated token, never
 * from request headers such as X-User-Id.
 */
@Configuration
@EnableWebSecurity
@EnableMethodSecurity
@EnableConfigurationProperties({SecurityProperties.class, RateLimitProperties.class})
public class SecurityConfig {

    @Bean
    SecurityFilterChain securityFilterChain(HttpSecurity http, JwtDecoder jwtDecoder,
                                            ProblemAuthenticationEntryPoint entryPoint,
                                            ProblemAccessDeniedHandler accessDeniedHandler,
                                            RateLimitProperties rateLimits, RateLimitStore rateLimitStore,
                                            SecurityProblemWriter problems) throws Exception {
        http
                // per-user limits: after token validation, before authorization (see UserRateLimitFilter)
                .addFilterAfter(new UserRateLimitFilter(rateLimits, rateLimitStore, problems, Clock.systemUTC()),
                        BearerTokenAuthenticationFilter.class)
                .csrf(AbstractHttpConfigurer::disable)
                .httpBasic(AbstractHttpConfigurer::disable)
                .formLogin(AbstractHttpConfigurer::disable)
                .logout(AbstractHttpConfigurer::disable)
                .requestCache(AbstractHttpConfigurer::disable)
                .sessionManagement(s -> s.sessionCreationPolicy(SessionCreationPolicy.STATELESS))
                .cors(c -> { })
                .authorizeHttpRequests(a -> a
                        .dispatcherTypeMatchers(DispatcherType.ERROR).permitAll()
                        .requestMatchers(HttpMethod.GET, "/actuator/health", "/actuator/health/liveness",
                                "/actuator/health/readiness").permitAll()
                        // URL rules mirror the @PreAuthorize matrix (Roles). They run before request-body
                        // validation, so a role that may not call an endpoint gets 403, never a 400 that
                        // reveals validation rules. @PreAuthorize on each method remains the second layer.
                        .requestMatchers(HttpMethod.POST, "/api/v1/parcels").hasAnyRole(Roles.LOAN_OFFICER, Roles.ADMIN)
                        .requestMatchers(HttpMethod.PUT, "/api/v1/parcels/*").hasAnyRole(Roles.LOAN_OFFICER, Roles.ADMIN)
                        .requestMatchers(HttpMethod.POST, "/api/v1/assessments", "/api/v1/assessments/*/decision")
                                .hasAnyRole(Roles.LOAN_OFFICER, Roles.ADMIN)
                        .requestMatchers(HttpMethod.GET, "/api/v1/decisions").hasAnyRole(Roles.CREDIT_MANAGER, Roles.ADMIN)
                        .requestMatchers(HttpMethod.GET, "/api/v1/audit-events").hasRole(Roles.ADMIN)
                        .requestMatchers(HttpMethod.GET, "/api/v1/model-info")
                                .hasAnyRole(Roles.RISK_ANALYST, Roles.CREDIT_MANAGER, Roles.ADMIN)
                        .requestMatchers(HttpMethod.POST, "/api/v1/narrative/draft-comment",
                                "/api/v1/narrative/override-coach")
                                .hasAnyRole(Roles.LOAN_OFFICER, Roles.ADMIN)
                        .requestMatchers("/api/v1/narrative/**")
                                .hasAnyRole(Roles.LOAN_OFFICER, Roles.CREDIT_MANAGER, Roles.RISK_ANALYST, Roles.ADMIN)
                        .requestMatchers(HttpMethod.GET, "/api/v1/me").authenticated()
                        .requestMatchers("/api/v1/**")
                                .hasAnyRole(Roles.LOAN_OFFICER, Roles.CREDIT_MANAGER, Roles.RISK_ANALYST, Roles.ADMIN)
                        .anyRequest().denyAll())
                .oauth2ResourceServer(o -> o
                        .jwt(j -> j.decoder(jwtDecoder).jwtAuthenticationConverter(new KeycloakRoleConverter()))
                        .authenticationEntryPoint(entryPoint)
                        .accessDeniedHandler(accessDeniedHandler))
                .exceptionHandling(e -> e.authenticationEntryPoint(entryPoint).accessDeniedHandler(accessDeniedHandler))
                .headers(h -> h
                        .frameOptions(f -> f.deny())
                        .contentSecurityPolicy(csp -> csp.policyDirectives("default-src 'none'; frame-ancestors 'none'")));
        return http.build();
    }

    /** Verifies RS256 signatures against the realm's published keys (cached; refreshed on unknown key ids). */
    @Bean
    JwtDecoder jwtDecoder(SecurityProperties props) {
        SimpleClientHttpRequestFactory http = new SimpleClientHttpRequestFactory();
        http.setConnectTimeout(Duration.ofSeconds(3));
        http.setReadTimeout(Duration.ofSeconds(5));
        NimbusJwtDecoder decoder = NimbusJwtDecoder.withJwkSetUri(props.effectiveJwkSetUri())
                .jwsAlgorithm(SignatureAlgorithm.RS256)
                .restOperations(new RestTemplate(http))
                .build();
        decoder.setJwtValidator(tokenValidator(props));
        return decoder;
    }

    /**
     * Claim checks applied after the signature check: {@code exp} present and not passed, {@code nbf} not in the
     * future (with clock skew), {@code iss} equals the configured issuer exactly, {@code aud} contains the
     * configured audience, {@code sub} present.
     */
    public static OAuth2TokenValidator<Jwt> tokenValidator(SecurityProperties props) {
        String audience = props.audience();
        return new DelegatingOAuth2TokenValidator<>(List.of(
                new JwtClaimValidator<Instant>(JwtClaimNames.EXP, Objects::nonNull),
                new JwtTimestampValidator(props.clockSkew()),
                new JwtIssuerValidator(props.issuerUri()),
                new JwtClaimValidator<List<String>>(JwtClaimNames.AUD, aud -> aud != null && aud.contains(audience)),
                new JwtClaimValidator<String>(JwtClaimNames.SUB, sub -> sub != null && !sub.isBlank())));
    }

    /**
     * Chooses the rate-limit backing store from {@code kshetrapal.rate-limit.store}. REDIS requires
     * {@link StringRedisTemplate} to be on the classpath and configured ({@code spring.data.redis.*}); the
     * bean is resolved lazily so dev deployments without Redis still start.
     */
    @Bean
    RateLimitStore rateLimitStore(RateLimitProperties props,
                                  ObjectProvider<StringRedisTemplate> redisTemplate) {
        if (props.store() == RateLimitProperties.Store.REDIS) {
            StringRedisTemplate rt = redisTemplate.getIfAvailable();
            if (rt == null) {
                throw new IllegalStateException(
                        "kshetrapal.rate-limit.store=redis but no StringRedisTemplate is configured. "
                                + "Set spring.data.redis.host/port and include spring-boot-starter-data-redis.");
            }
            return new RedisRateLimitStore(rt);
        }
        return new InMemoryRateLimitStore();
    }

    /** Explicit origin allow-list; no wildcard, no credentials (tokens travel in the Authorization header). */
    @Bean
    CorsConfigurationSource corsConfigurationSource(SecurityProperties props) {
        CorsConfiguration cors = new CorsConfiguration();
        cors.setAllowedOrigins(props.allowedOrigins());
        cors.setAllowedMethods(List.of("GET", "POST", "PUT", "OPTIONS"));
        cors.setAllowedHeaders(List.of("Authorization", "Content-Type", "Idempotency-Key", "X-Request-Id"));
        cors.setExposedHeaders(List.of("Location", "X-Request-Id", "WWW-Authenticate", "Retry-After"));
        cors.setAllowCredentials(false);
        cors.setMaxAge(Duration.ofMinutes(30));
        UrlBasedCorsConfigurationSource source = new UrlBasedCorsConfigurationSource();
        source.registerCorsConfiguration("/api/**", cors);
        return source;
    }
}
