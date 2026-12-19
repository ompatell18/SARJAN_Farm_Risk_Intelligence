package com.kshetrapal.coreapi.integration;

import static org.assertj.core.api.Assertions.assertThat;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.support.TestJwts;
import java.util.List;
import java.util.UUID;
import org.junit.jupiter.api.Test;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.test.context.TestPropertySource;

/** The per-user limit is wired into the real security chain: 429 with Retry-After, no business effect. */
@TestPropertySource(properties = {"kshetrapal.rate-limit.writes-per-minute=2", "kshetrapal.rate-limit.requests-per-minute=4"})
class RateLimitIT extends IntegrationTestBase {

    @Test
    void writesOverTheLimitGet429AndAreNotProcessed() throws Exception {
        String bearer = "Bearer " + TestJwts.builder()
                .user(new TestJwts.User(UUID.randomUUID().toString(), "dev-officer-rl", List.of("LOAN_OFFICER"))).sign();
        String parcel = uniqueParcelId();
        // two writes allowed (the second is a duplicate parcel: 409, still counted)
        for (int i = 0; i < 2; i++) {
            mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, bearer)
                    .contentType(MediaType.APPLICATION_JSON).content(parcelJson(parcel, polygon(0.30))));
        }
        long before = jdbc.sql("SELECT count(*) FROM audit_events").query(Long.class).single();
        mvc.perform(post("/api/v1/parcels").header(HttpHeaders.AUTHORIZATION, bearer)
                        .contentType(MediaType.APPLICATION_JSON).content(parcelJson(uniqueParcelId(), polygon(0.31))))
                .andExpect(status().isTooManyRequests())
                .andExpect(header().exists("Retry-After"))
                .andExpect(jsonPath("$.code").value("RATE_LIMITED"));
        assertThat(jdbc.sql("SELECT count(*) FROM audit_events").query(Long.class).single()).isEqualTo(before);

        // overall budget: 4 requests per minute, so the next read is also limited
        mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, bearer)).andExpect(status().isOk());
        mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, bearer)).andExpect(status().isTooManyRequests());

        // unauthenticated calls are never counted against anyone and still get 401
        mvc.perform(get("/api/v1/me").header(HttpHeaders.AUTHORIZATION, "Bearer not-a-jwt")).andExpect(status().isUnauthorized());
    }
}
