package com.aastha.backend.ml;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonInclude;
import com.fasterxml.jackson.annotation.JsonProperty;

import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

import java.util.Base64;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/** Requests and answers of the Aastha ML service (POST /v1/analyze/campaign). */
public final class MlModels {

    private MlModels() {
    }

    // ---------- request ----------

    /** Null fields are left out: the service refuses "images": null. */
    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record CampaignInput(
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("category") String category,
            @JsonProperty("text") String text,
            @JsonProperty("patient_name") String patientName,
            @JsonProperty("hospital") String hospital,
            @JsonProperty("amount_bdt") Double amountBdt,
            @JsonProperty("payment_number") String paymentNumber,
            @JsonProperty("documents") List<DocumentInput> documents,
            @JsonProperty("images") List<String> images
    ) {
    }

    @JsonInclude(JsonInclude.Include.NON_NULL)
    public record DocumentInput(
            @JsonProperty("doc_id") String docId,
            @JsonProperty("doc_type") String docType,
            @JsonProperty("text") String text,
            @JsonProperty("image_b64") String imageB64
    ) {
        /** The uploaded PNG, JPG, WebP or PDF. documentType is the value of the upload form, e.g. HOSPITAL_ESTIMATE. */
        public static DocumentInput ofFile(String id, String documentType, byte[] file) {
            return new DocumentInput(id, MlModels.docType(documentType), null, Base64.getEncoder().encodeToString(file));
        }

        /** The name of ofFile in version 0.3.0. */
        public static DocumentInput ofImage(String id, String documentType, byte[] pngOrJpg) {
            return ofFile(id, documentType, pngOrJpg);
        }
    }

    /** MEDICAL, DISASTER, EMERGENCY to the names used by the service. */
    public static String category(String campaignCategory) {
        return switch (campaignCategory.toUpperCase(Locale.ROOT)) {
            case "DISASTER" -> "disaster";
            case "EMERGENCY" -> "personal";
            default -> "medical";
        };
    }

    /** Document types of the upload form to the types used by the service. */
    public static String docType(String documentType) {
        return switch (documentType.toUpperCase(Locale.ROOT)) {
            case "HOSPITAL_ESTIMATE", "SUPPLY_QUOTATION", "EXPENSE_BREAKDOWN" -> "cost_estimate";
            case "DIAGNOSTIC_REPORT", "HOSPITAL_DISCHARGE" -> "diagnostic_report";
            case "DOCTOR_PRESCRIPTION" -> "prescription";
            case "PAID_STORE_VOUCHER" -> "invoice";
            case "PATIENT_NID", "APPLICANT_NID" -> "id_document";
            default -> "other";
        };
    }

    /** What the verifier found out. No names and no notes: they stay in this backend. */
    public record Decision(
            @JsonProperty("outcome") @NotNull @Pattern(regexp = "genuine|faulty|unsure", message = "must be genuine, faulty or unsure") String outcome,
            @JsonProperty("wrong_signals") @Size(max = 30) List<@NotNull @Pattern(regexp = "[A-Z_]{1,60}") String> wrongSignals
    ) {
    }

    // ---------- answer ----------

    /** state: queued, running, done, failed or replaced. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Job(
            @JsonProperty("job_id") String jobId,
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("state") String state,
            @JsonProperty("result") AnalysisResult result
    ) {
    }

    /** riskLevel: low_concern, review_required or high_concern. Advice for the verifier, never a decision. */
    @JsonIgnoreProperties(ignoreUnknown = true)
    public record AnalysisResult(
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("risk_level") String riskLevel,
            @JsonProperty("risk_score") double riskScore,
            @JsonProperty("claim_fields") Map<String, Object> claimFields,
            @JsonProperty("documents") List<Map<String, Object>> documents,
            @JsonProperty("signals") List<Signal> signals,
            @JsonProperty("case_matches") List<CaseMatch> caseMatches,
            @JsonProperty("model_versions") Map<String, String> modelVersions,
            @JsonProperty("disclaimer") String disclaimer
    ) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record Signal(
            @JsonProperty("code") String code,
            @JsonProperty("severity") double severity,
            @JsonProperty("message_en") String messageEn,
            @JsonProperty("message_bn") String messageBn,
            @JsonProperty("evidence") Map<String, Object> evidence
    ) {
    }

    @JsonIgnoreProperties(ignoreUnknown = true)
    public record CaseMatch(
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("score") double score,
            @JsonProperty("relation") String relation,
            @JsonProperty("shared") List<String> shared,
            @JsonProperty("reasons") List<String> reasons
    ) {
    }
}
