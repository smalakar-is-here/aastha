package com.aastha.backend.ml;

import com.aastha.backend.ml.MlAnalysis.State;
import com.aastha.backend.ml.MlModels.CampaignInput;
import com.aastha.backend.ml.MlModels.DocumentInput;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.boot.test.context.TestConfiguration;
import org.springframework.boot.webmvc.test.autoconfigure.AutoConfigureMockMvc;
import org.springframework.context.annotation.Bean;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;
import org.springframework.test.web.servlet.request.RequestPostProcessor;
import org.springframework.web.client.RestClient;
import tools.jackson.databind.json.JsonMapper;

import java.time.Instant;
import java.util.List;
import java.util.Map;
import java.util.Optional;
import java.util.concurrent.ConcurrentHashMap;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.springframework.security.test.web.servlet.request.SecurityMockMvcRequestPostProcessors.user;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.put;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

/**
 * The whole way from a submitted campaign to the page of the verifier, with a real PostgreSQL and a real ML service. Needs
 * DATABASE_URL, DATABASE_USERNAME, DATABASE_PASSWORD, JWT_SECRET, ML_SERVICE_URL and AASTHA_ML_E2E=true.
 */
@SpringBootTest(properties = "aastha.ml.poll-seconds=86400") // the tests call work() themselves
@AutoConfigureMockMvc
@EnabledIfEnvironmentVariable(named = "AASTHA_ML_E2E", matches = "true")
class MlAnalysisServiceTest {

    /** Stands for the campaigns of the backend. */
    static class Campaigns implements CampaignEvidence {
        final Map<String, CampaignInput> all = new ConcurrentHashMap<>();
        Runnable whileLoading = () -> { };

        @Override
        public Optional<CampaignInput> load(String campaignId) {
            CampaignInput found = all.get(campaignId);
            whileLoading.run();
            return Optional.ofNullable(found);
        }
    }

    @TestConfiguration
    static class Config {
        @Bean
        Campaigns campaigns() {
            return new Campaigns();
        }
    }

    @Autowired MlAnalysisService service;
    @Autowired MlAnalysisRepository analyses;
    @Autowired Campaigns campaigns;
    @Autowired ObjectProvider<CampaignEvidence> evidence;
    @Autowired JsonMapper json;
    @Autowired MockMvc web;

    static final RequestPostProcessor VERIFIER = user("verifier@aastha.test").roles("VERIFIER");
    static final RequestPostProcessor AUDITOR = user("auditor@aastha.test").roles("AUDITOR");
    static final RequestPostProcessor FUNDRAISER = user("fundraiser@aastha.test").roles("FUNDRAISER");
    final RestClient ml = RestClient.create(System.getenv("ML_SERVICE_URL"));

    @BeforeEach
    void clean() {
        campaigns.whileLoading = () -> { };
        analyses.deleteAll();
    }

    void submit(String id, String patient, String hospital, double amount) {
        DocumentInput estimate = new DocumentInput("doc-1", MlModels.docType("HOSPITAL_ESTIMATE"),
                "Square Hospital\nCOST ESTIMATE\nPatient Name: Nasrin Akter\nDiagnosis: Heart Disease\nTotal: Tk 3,00,000", null);
        campaigns.all.put(id, new CampaignInput(id, MlModels.category("MEDICAL"), "আমার মা খুব অসুস্থ। সাহায্য প্রয়োজন।",
                patient, hospital, amount, null, List.of(estimate), null));
        service.request(id);
    }

    MlAnalysis row(String id) {
        return analyses.findById(id).orElseThrow();
    }

    void workUntil(String id, State state) throws InterruptedException {
        for (int i = 0; i < 300 && row(id).state != state; i++) {
            service.work();
            Thread.sleep(100);
        }
        assertEquals(state, row(id).state, row(id).error);
    }

    @Test
    void fromTheSubmittedCampaignToTheDecision() throws Exception {
        web.perform(get("/api/v1/campaigns/e2e-1/analysis").with(VERIFIER)).andExpect(jsonPath("$.state").value("NONE"));
        submit("e2e-1", "Kamal Hossain", "Dhaka Medical College Hospital", 950000);
        web.perform(get("/api/v1/campaigns/e2e-1/analysis").with(VERIFIER)).andExpect(jsonPath("$.state").value("WAITING"));
        web.perform(put("/api/v1/campaigns/e2e-1/analysis/decision").with(VERIFIER).contentType(MediaType.APPLICATION_JSON)
                .content("{\"outcome\":\"faulty\"}")).andExpect(status().isConflict());
        workUntil("e2e-1", State.DONE);

        web.perform(get("/api/v1/campaigns/e2e-1/analysis").with(AUDITOR)).andExpect(status().isOk())
                .andExpect(jsonPath("$.result.risk_level").value("high_concern"))
                .andExpect(jsonPath("$.result.signals[?(@.code == 'HOSPITAL_MISMATCH')].message_bn").isNotEmpty());
        web.perform(get("/api/v1/analyses").param("campaignId", "e2e-1", "unknown").with(VERIFIER))
                .andExpect(jsonPath("$.length()").value(1));

        String decision = "{\"outcome\":\"faulty\",\"wrong_signals\":[\"PATIENT_NAME_MISMATCH\"]}";
        web.perform(put("/api/v1/campaigns/e2e-1/analysis/decision").with(VERIFIER).contentType(MediaType.APPLICATION_JSON).content(decision))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.decision.outcome").value("faulty"))
                .andExpect(jsonPath("$.decision.decidedBy").value("verifier@aastha.test"));
        service.work();
        assertTrue(row("e2e-1").decisionSent);
        List<?> decisions = ml.get().uri("/v1/decisions").retrieve().body(List.class);
        assertTrue(decisions.toString().contains("PATIENT_NAME_MISMATCH"));
        assertFalse(decisions.toString().contains("verifier@"));

        service.erase("e2e-1");
        web.perform(get("/api/v1/campaigns/e2e-1/analysis").with(VERIFIER)).andExpect(jsonPath("$.state").value("NONE"));
        service.work();
        assertTrue(analyses.findById("e2e-1").isEmpty());
        int status = ml.get().uri("/v1/cases/e2e-1/graph").exchange((request, answer) -> answer.getStatusCode().value());
        assertEquals(404, status);
    }

    @Test
    void onlyVerifiersAndAuditorsSeeIt() throws Exception {
        String path = "/api/v1/campaigns/e2e-2/analysis";
        web.perform(get(path)).andExpect(status().is4xxClientError());
        web.perform(get(path).with(FUNDRAISER)).andExpect(status().isForbidden());
        web.perform(get("/api/v1/analyses").param("campaignId", "e2e-2").with(FUNDRAISER)).andExpect(status().isForbidden());
        web.perform(post(path).with(FUNDRAISER)).andExpect(status().isForbidden());
        web.perform(post(path).with(AUDITOR)).andExpect(status().isForbidden());
        String decision = "{\"outcome\":\"genuine\"}";
        web.perform(put(path + "/decision").with(AUDITOR).contentType(MediaType.APPLICATION_JSON).content(decision)).andExpect(status().isForbidden());
        web.perform(put(path + "/decision").with(VERIFIER).contentType(MediaType.APPLICATION_JSON).content("{\"outcome\":\"fraud\"}"))
                .andExpect(status().isBadRequest());
        web.perform(post(path).with(VERIFIER)).andExpect(status().isAccepted()).andExpect(jsonPath("$.state").value("WAITING"));
    }

    @Test
    void whileTheServiceIsDownTheCampaignWaits() throws Exception {
        MlAnalysisService offline = new MlAnalysisService(analyses, new AasthaMlClient("http://localhost:1", "", 2), evidence, json);
        submit("e2e-3", "Nasrin Akter", "Square Hospital", 300000);
        offline.work();
        assertEquals(State.WAITING, row("e2e-3").state);
        assertTrue(row("e2e-3").nextTry.isAfter(Instant.now().plusSeconds(5)));
        service.request("e2e-3"); // or 10 seconds later by itself
        workUntil("e2e-3", State.DONE);
        assertTrue(row("e2e-3").result.contains("low_concern"));
    }

    @Test
    void whatCannotBeAnalyzedSaysWhy() throws Exception {
        service.request("e2e-missing");
        campaigns.all.put("e2e-bad", new CampaignInput("e2e-bad", "no-such-category", "help", null, null, null, null, List.of(), null));
        service.request("e2e-bad");
        submit("e2e-good", "Nasrin Akter", "Square Hospital", 300000);
        service.work();
        assertEquals("The campaign was not found.", row("e2e-missing").error);
        assertEquals("The ML service does not understand the data of this campaign.", row("e2e-bad").error);
        workUntil("e2e-good", State.DONE);
        web.perform(get("/api/v1/campaigns/e2e-missing/analysis").with(VERIFIER)).andExpect(jsonPath("$.state").value("FAILED"));
    }

    @Test
    void aJobTheServiceForgotIsSentAgain() throws Exception {
        submit("e2e-4", "Nasrin Akter", "Square Hospital", 300000);
        service.work();
        MlAnalysis a = row("e2e-4");
        a.state = State.RUNNING;
        a.result = null;
        a.jobId = "forgotten";
        analyses.save(a);
        service.work();
        assertEquals(State.WAITING, row("e2e-4").state);
        assertNull(row("e2e-4").jobId);
        workUntil("e2e-4", State.DONE);
    }

    @Test
    void aChangeDuringTheAnalysisIsNotLost() throws Exception {
        submit("e2e-5", "Nasrin Akter", "Square Hospital", 300000);
        campaigns.whileLoading = () -> { // the fundraiser changes the campaign at the worst moment
            campaigns.whileLoading = () -> { };
            submit("e2e-5", "Kamal Hossain", "Dhaka Medical College Hospital", 950000);
        };
        service.work();
        assertEquals(State.WAITING, row("e2e-5").state);
        workUntil("e2e-5", State.DONE);
        assertTrue(row("e2e-5").result.contains("high_concern"));
    }
}
