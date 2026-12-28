package com.aastha.backend.ml;

import com.aastha.backend.ml.MlModels.AnalysisResult;
import com.aastha.backend.ml.MlModels.CampaignInput;
import com.aastha.backend.ml.MlModels.DocumentInput;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledIfEnvironmentVariable;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

/** Needs a running ML service: AASTHA_ML_BASE_URL=http://localhost:8000 ./mvnw test -Dtest=AasthaMlClientTest */
class AasthaMlClientTest {

    private static CampaignInput campaign(String id, String patient, String hospital, double amount) {
        DocumentInput estimate = new DocumentInput("doc-1", MlModels.docType("HOSPITAL_ESTIMATE"),
                "Square Hospital\nCOST ESTIMATE\nPatient Name: Nasrin Akter\nDiagnosis: Heart Disease\nTotal: Tk 3,00,000", null);
        return new CampaignInput(id, MlModels.category("MEDICAL"), "আমার মা খুব অসুস্থ। সাহায্য প্রয়োজন।",
                patient, hospital, amount, null, List.of(estimate), null);
    }

    @Test
    @EnabledIfEnvironmentVariable(named = "AASTHA_ML_BASE_URL", matches = "http.*")
    void honestCampaignIsLowAndFalseClaimIsHigh() {
        AasthaMlClient client = service(System.getenv().getOrDefault("AASTHA_ML_API_KEY", ""));

        AnalysisResult honest = client.analyzeExternalPost(campaign("java-1", "Nasrin Akter", "Square Hospital", 300000)).orElseThrow();
        assertEquals("low_concern", honest.riskLevel());

        AnalysisResult faulty = client.analyzeExternalPost(campaign("java-2", "Kamal Hossain", "Dhaka Medical College Hospital", 950000)).orElseThrow();
        assertEquals("high_concern", faulty.riskLevel());
        assertTrue(faulty.signals().stream().anyMatch(s -> s.code().equals("HOSPITAL_MISMATCH") && !s.messageBn().isBlank()));
    }

    @Test
    @EnabledIfEnvironmentVariable(named = "AASTHA_ML_BASE_URL", matches = "http.*")
    void readsAPdfAndErasesACampaign() throws Exception {
        AasthaMlClient client = service(System.getenv().getOrDefault("AASTHA_ML_API_KEY", ""));
        byte[] pdf = Files.readAllBytes(Path.of("../integration/tests/bill.pdf"));
        CampaignInput input = new CampaignInput("java-4", "medical", "সাহায্য প্রয়োজন।", "Ayesha Mondal", null, 510000.0, null,
                List.of(DocumentInput.ofFile("bill", "HOSPITAL_ESTIMATE", pdf)), null);
        AnalysisResult result = client.analyzeCampaign(input).orElseThrow();
        // without OCR the page cannot be read, and the verifier is told so
        assertEquals("true".equals(System.getenv("AASTHA_ML_OCR")), result.signals().stream().noneMatch(s -> s.code().equals("DOC_UNREADABLE")));
        assertTrue(client.eraseCampaign("java-4"));
    }

    @Test
    @EnabledIfEnvironmentVariable(named = "AASTHA_ML_API_KEY", matches = ".+")
    void aWrongKeyGivesAnEmptyAnswer() {
        assertTrue(service("wrong").analyzeExternalPost(campaign("java-5", "Nasrin Akter", "Square Hospital", 300000)).isEmpty());
    }

    private static AasthaMlClient service(String key) {
        return new AasthaMlClient(System.getenv("AASTHA_ML_BASE_URL"), key, 120);
    }

    @Test
    void unreachableServiceGivesAnEmptyAnswer() {
        AasthaMlClient client = new AasthaMlClient("http://localhost:1", "", 2);
        assertTrue(client.analyzeCampaign(campaign("java-3", "Nasrin Akter", "Square Hospital", 300000)).isEmpty());
    }
}
