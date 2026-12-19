package com.kshetrapal.coreapi.support;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;

import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.MockMvcBuilderCustomizer;
import org.springframework.context.annotation.Bean;
import org.springframework.http.HttpHeaders;

/**
 * Default authentication for tests written before Phase 7, so they keep testing business behaviour as an
 * authenticated loan officer. A request that sets its own Authorization header (or post-processor) wins.
 */
public final class DefaultAuth {

    private DefaultAuth() {
    }

    /** Slices: an already-authenticated LOAN_OFFICER (spring-security-test jwt()). */
    @TestConfiguration(proxyBeanMethods = false)
    public static class Officer {
        @Bean
        MockMvcBuilderCustomizer defaultOfficerJwt() {
            return builder -> builder.defaultRequest(get("/").with(TestJwts.jwtFor(TestJwts.OFFICER)));
        }
    }

    /** Integration tests: a real RS256 token for LOAN_OFFICER, validated by the application's decoder. */
    @TestConfiguration(proxyBeanMethods = false)
    public static class OfficerBearer {
        @Bean
        MockMvcBuilderCustomizer defaultOfficerBearer() {
            return builder -> builder.defaultRequest(get("/").header(HttpHeaders.AUTHORIZATION, TestJwts.OFFICER.bearer()));
        }
    }
}
