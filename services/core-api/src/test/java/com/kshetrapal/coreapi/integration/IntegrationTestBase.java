package com.kshetrapal.coreapi.integration;

import com.kshetrapal.coreapi.support.DefaultAuth;
import com.kshetrapal.coreapi.support.TestJwts;
import org.springframework.context.annotation.Import;
import org.springframework.test.context.DynamicPropertyRegistry;
import org.springframework.test.context.DynamicPropertySource;

/**
 * Integration tests with tokens from the in-process test issuer ({@link TestJwts}). Requests carry a real
 * RS256 access token for a LOAN_OFFICER by default; a test that sends its own Authorization header acts as
 * that user instead.
 */
@Import(DefaultAuth.OfficerBearer.class)
public abstract class IntegrationTestBase extends PostgisTestBase {

    @DynamicPropertySource
    static void testIssuer(DynamicPropertyRegistry registry) {
        TestJwts.register(registry);
    }
}
