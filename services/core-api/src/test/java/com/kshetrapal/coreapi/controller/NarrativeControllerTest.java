package com.kshetrapal.coreapi.controller;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.doThrow;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.kshetrapal.coreapi.client.EngineException;
import com.kshetrapal.coreapi.client.EngineException.Kind;
import com.kshetrapal.coreapi.client.NarrativeEngineClient;
import com.kshetrapal.coreapi.support.DefaultAuth;
import com.kshetrapal.coreapi.support.SecuredSlice;
import com.kshetrapal.coreapi.support.TestJwts;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.webmvc.test.autoconfigure.WebMvcTest;
import org.springframework.context.annotation.Import;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;

@WebMvcTest(NarrativeController.class)
@SecuredSlice
@Import(DefaultAuth.Officer.class)
class NarrativeControllerTest {

    @Autowired
    MockMvc mvc;

    @MockitoBean
    NarrativeEngineClient engine;

    static final String ASSESSMENT = "{\"assessment\":{\"status\":\"completed\",\"risk\":{\"band\":\"Low\"}}}";

    static JsonNode ok(String kind) throws Exception {
        return JsonMapper.builder().build().readTree(
                "{\"text\":\"Hello officer.\",\"meta\":{\"kind\":\"" + kind
                        + "\",\"model\":\"fake\",\"cached\":false,\"prompt_tokens\":10,"
                        + "\"completion_tokens\":20,\"duration_ms\":42,\"generated_at\":1700000000}}");
    }

    @Test
    void briefReturnsEngineBody() throws Exception {
        when(engine.post(eq("/api/v1/narrative/brief"), any())).thenReturn(ok("brief"));
        mvc.perform(post("/api/v1/narrative/brief").contentType(MediaType.APPLICATION_JSON).content(ASSESSMENT))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.text").value("Hello officer."))
                .andExpect(jsonPath("$.meta.kind").value("brief"))
                .andExpect(jsonPath("$.meta.model").value("fake"));
    }

    @Test
    void draftCommentValidatesDecision() throws Exception {
        String body = "{\"assessment\":{},\"decision\":\"NOT_A_DECISION\"}";
        mvc.perform(post("/api/v1/narrative/draft-comment").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    void draftCommentForwardsNote() throws Exception {
        when(engine.post(eq("/api/v1/narrative/draft-comment"), any())).thenReturn(ok("draft_comment"));
        String body = "{\"assessment\":{},\"decision\":\"APPROVE\",\"officerNote\":\"visited on 10 Dec\"}";
        mvc.perform(post("/api/v1/narrative/draft-comment").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.meta.kind").value("draft_comment"));
    }

    @Test
    void overrideCoachForwarded() throws Exception {
        when(engine.post(eq("/api/v1/narrative/override-coach"), any())).thenReturn(ok("override_coach"));
        String body = "{\"assessment\":{},\"decision\":\"APPROVE\",\"officerReason\":\"personally known\"}";
        mvc.perform(post("/api/v1/narrative/override-coach").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk());
    }

    @Test
    void farmerLetterValidatesLanguage() throws Exception {
        String bad = "{\"assessment\":{},\"language\":\"fr\"}";
        mvc.perform(post("/api/v1/narrative/farmer-letter").contentType(MediaType.APPLICATION_JSON).content(bad))
                .andExpect(status().isBadRequest());
    }

    @Test
    void farmerLetterHappyPath() throws Exception {
        when(engine.post(eq("/api/v1/narrative/farmer-letter"), any())).thenReturn(ok("farmer_letter"));
        String body = "{\"assessment\":{},\"language\":\"hi\"}";
        mvc.perform(post("/api/v1/narrative/farmer-letter").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk());
    }

    @Test
    void disabledEngineBecomes503() throws Exception {
        doThrow(new EngineException(Kind.UNAVAILABLE, "Narrative generation is disabled: set NARRATIVE_ENABLED=true"))
                .when(engine).post(any(), any());
        mvc.perform(post("/api/v1/narrative/brief").contentType(MediaType.APPLICATION_JSON).content(ASSESSMENT))
                .andExpect(status().isServiceUnavailable())
                .andExpect(jsonPath("$.code").value("NARRATIVE_DISABLED"));
    }

    @Test
    void timeoutBecomes504() throws Exception {
        doThrow(new EngineException(Kind.TIMEOUT, "slow")).when(engine).post(any(), any());
        mvc.perform(post("/api/v1/narrative/brief").contentType(MediaType.APPLICATION_JSON).content(ASSESSMENT))
                .andExpect(status().isGatewayTimeout())
                .andExpect(jsonPath("$.code").value("NARRATIVE_TIMEOUT"));
    }

    @Test
    void rejectedBecomes422() throws Exception {
        doThrow(new EngineException(Kind.REJECTED_REQUEST, "bad input")).when(engine).post(any(), any());
        mvc.perform(post("/api/v1/narrative/brief").contentType(MediaType.APPLICATION_JSON).content(ASSESSMENT))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.code").value("NARRATIVE_INVALID"));
    }

    @Test
    void reportForwardsAudienceAndLanguage() throws Exception {
        when(engine.post(eq("/api/v1/narrative/report"), any())).thenReturn(ok("report_officer"));
        String body = "{\"assessment\":{},\"decision\":{\"decision\":\"APPROVE\"},\"audience\":\"officer\",\"language\":\"en\"}";
        mvc.perform(post("/api/v1/narrative/report").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.meta.kind").value("report_officer"));
    }

    @Test
    void reportRejectsUnknownAudience() throws Exception {
        String body = "{\"assessment\":{},\"decision\":{\"decision\":\"APPROVE\"},\"audience\":\"regulator\",\"language\":\"en\"}";
        mvc.perform(post("/api/v1/narrative/report").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    void reportRejectsMissingDecision() throws Exception {
        String body = "{\"assessment\":{},\"audience\":\"farmer\",\"language\":\"hi\"}";
        mvc.perform(post("/api/v1/narrative/report").contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    void healthForwarded() throws Exception {
        when(engine.health()).thenReturn(JsonMapper.builder().build().readTree(
                "{\"enabled\":true,\"model\":\"gpt-4o-mini\",\"cache_size\":0}"));
        mvc.perform(get("/api/v1/narrative/health"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.enabled").value(true));
    }

    @Test
    void creditManagerCannotDraftComment() throws Exception {
        when(engine.post(any(), any())).thenReturn(ok("draft_comment"));
        String body = "{\"assessment\":{},\"decision\":\"APPROVE\"}";
        mvc.perform(post("/api/v1/narrative/draft-comment")
                        .with(TestJwts.jwtFor(TestJwts.MANAGER))
                        .contentType(MediaType.APPLICATION_JSON).content(body))
                .andExpect(status().isForbidden());
    }

    @Test
    void creditManagerCanRequestBrief() throws Exception {
        when(engine.post(any(), any())).thenReturn(ok("brief"));
        mvc.perform(post("/api/v1/narrative/brief")
                        .with(TestJwts.jwtFor(TestJwts.MANAGER))
                        .contentType(MediaType.APPLICATION_JSON).content(ASSESSMENT))
                .andExpect(status().isOk());
    }
}
