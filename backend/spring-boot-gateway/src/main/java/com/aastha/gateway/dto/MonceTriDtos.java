package com.aastha.gateway.dto;

import com.fasterxml.jackson.annotation.JsonProperty;
import jakarta.validation.Valid;
import jakarta.validation.constraints.DecimalMax;
import jakarta.validation.constraints.DecimalMin;
import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import java.time.Instant;
import java.util.List;
import java.util.Map;

/**
 * Data Transfer Objects aligned with Project AASTHA ML v0.2.0 OpenAPI contracts
 * ({@code /v2/triage/monce-tri}, {@code /v2/handwriting/cw-alg},
 * {@code /v2/case-linking/snr-gate}, and {@code /v2/health/sota}).
 */
public final class MonceTriDtos {

    private MonceTriDtos() {
    }

    /**
     * Aligned 1:1 with {@code AasthaMilestoneEscrow.sol} TriageDecision enum.
     */
    public enum TriageDecision {
        AUTO_APPROVE(1),
        HUMAN_REVIEW(2),
        AUTO_FLAG(3);

        private final int onChainCode;

        TriageDecision(int onChainCode) {
            this.onChainCode = onChainCode;
        }

        public int onChainCode() {
            return onChainCode;
        }
    }

    public record DocumentInput(
            @NotBlank @JsonProperty("doc_id") String docId,
            @JsonProperty("doc_type") String docType,
            @JsonProperty("text") String text,
            @JsonProperty("image_b64") String imageB64
    ) {
    }

    public record ModalitySignals(
            @DecimalMin("0.0") @DecimalMax("1.0")
            @JsonProperty("claim_doc_consistency") Double claimDocConsistency,
            @DecimalMin("0.0") @DecimalMax("1.0")
            @JsonProperty("visual_reuse_score") Double visualReuseScore,
            @DecimalMin("0.0") @DecimalMax("1.0")
            @JsonProperty("graph_sybil_risk") Double graphSybilRisk,
            @DecimalMin("0.0") @DecimalMax("1.0")
            @JsonProperty("rx_lexicon_confidence") Double rxLexiconConfidence
    ) {
    }

    public record MonceTriRequest(
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("category") String category,
            @JsonProperty("source") String source,
            @NotBlank @JsonProperty("text") String text,
            @JsonProperty("payment_number") String paymentNumber,
            @DecimalMin("0.01") @DecimalMax("0.5")
            @JsonProperty("conformal_alpha") Double conformalAlpha,
            @Valid @JsonProperty("documents") List<DocumentInput> documents,
            @JsonProperty("images") List<String> images,
            @Valid @JsonProperty("modality_signals") ModalitySignals modalitySignals
    ) {
        public MonceTriRequest withCampaignId(String resolvedCampaignId) {
            return new MonceTriRequest(
                    resolvedCampaignId,
                    category != null ? category : "medical",
                    source != null ? source : "aastha",
                    text,
                    paymentNumber,
                    conformalAlpha != null ? conformalAlpha : 0.1,
                    documents != null ? documents : List.of(),
                    images != null ? images : List.of(),
                    modalitySignals
            );
        }
    }

    public record VerificationSignal(
            @JsonProperty("code") String code,
            @JsonProperty("severity") double severity,
            @JsonProperty("message_en") String messageEn,
            @JsonProperty("message_bn") String messageBn,
            @JsonProperty("evidence") Map<String, Object> evidence
    ) {
    }

    public record MonceTriResponse(
            @JsonProperty("schema_version") String schemaVersion,
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("triage_decision") TriageDecision triageDecision,
            @JsonProperty("calibrated_risk_score") double calibratedRiskScore,
            @JsonProperty("risk_score_bps") int riskScoreBps,
            @JsonProperty("conformal_alpha") double conformalAlpha,
            @JsonProperty("conformal_prediction_set") List<TriageDecision> conformalPredictionSet,
            @JsonProperty("set_size") int setSize,
            @JsonProperty("uncertainty_flag") boolean uncertaintyFlag,
            @JsonProperty("monotonicity_verified") boolean monotonicityVerified,
            @JsonProperty("modality_contributions") Map<String, Double> modalityContributions,
            @JsonProperty("signals") List<VerificationSignal> signals,
            @JsonProperty("ai_report_hash") String aiReportHash,
            @JsonProperty("model_versions") Map<String, String> modelVersions,
            @JsonProperty("evaluated_at") Instant evaluatedAt,
            @JsonProperty("disclaimer") String disclaimer
    ) {
    }

    public record CwAlgRequest(
            @NotBlank @JsonProperty("doc_id") String docId,
            @NotBlank @JsonProperty("image_b64") String imageB64,
            @JsonProperty("mode") String mode,
            @JsonProperty("lexicon_scope") String lexiconScope,
            @DecimalMin("0.0") @DecimalMax("1.0")
            @JsonProperty("min_confidence") Double minConfidence,
            @JsonProperty("adaptive_lambda") Boolean adaptiveLambda
    ) {
        public CwAlgRequest withDefaults() {
            return new CwAlgRequest(
                    docId,
                    imageB64,
                    mode != null ? mode : "page",
                    lexiconScope != null ? lexiconScope : "dgda_bd_2026",
                    minConfidence != null ? minConfidence : 0.65,
                    adaptiveLambda != null ? adaptiveLambda : Boolean.TRUE
            );
        }
    }

    public record CwAlgMedicineEntry(
            @JsonProperty("brand_name") String brandName,
            @JsonProperty("generic_name") String genericName,
            @JsonProperty("dosage_form") String dosageForm,
            @JsonProperty("strength") String strength,
            @JsonProperty("regimen") String regimen,
            @JsonProperty("ocr_confidence") double ocrConfidence,
            @JsonProperty("lexicon_similarity") double lexiconSimilarity,
            @JsonProperty("cw_alg_score") double cwAlgScore,
            @JsonProperty("box") List<Integer> box
    ) {
    }

    public record CwAlgWordEntry(
            @JsonProperty("text") String text,
            @JsonProperty("ocr_confidence") double ocrConfidence,
            @JsonProperty("lexicon_match") String lexiconMatch,
            @JsonProperty("cw_alg_score") double cwAlgScore,
            @JsonProperty("box") List<Integer> box
    ) {
    }

    public record CwAlgResponse(
            @JsonProperty("schema_version") String schemaVersion,
            @JsonProperty("doc_id") String docId,
            @JsonProperty("mode") String mode,
            @JsonProperty("raw_ocr_text") String rawOcrText,
            @JsonProperty("normalized_text") String normalizedText,
            @JsonProperty("overall_confidence") double overallConfidence,
            @JsonProperty("adaptive_lexicon_weight") double adaptiveLexiconWeight,
            @JsonProperty("requires_pharmacist_review") boolean requiresPharmacistReview,
            @JsonProperty("medicines") List<CwAlgMedicineEntry> medicines,
            @JsonProperty("words") List<CwAlgWordEntry> words,
            @JsonProperty("model_versions") Map<String, String> modelVersions,
            @JsonProperty("evaluated_at") Instant evaluatedAt,
            @JsonProperty("disclaimer") String disclaimer
    ) {
    }

    public record SnrCandidateLink(
            @NotBlank @JsonProperty("target_campaign_id") String targetCampaignId,
            @NotBlank @JsonProperty("relation") String relation,
            @DecimalMin("0.0") @DecimalMax("1.0")
            @JsonProperty("raw_similarity") double rawSimilarity,
            @JsonProperty("shared_attributes") List<String> sharedAttributes,
            @JsonProperty("benign_link_attested") boolean benignLinkAttested,
            @JsonProperty("onchain_link_hash") String onchainLinkHash
    ) {
    }

    public record SnrGateRequest(
            @NotBlank @JsonProperty("campaign_id") String campaignId,
            @DecimalMin("0.1") @DecimalMax("10.0")
            @JsonProperty("snr_threshold") Double snrThreshold,
            @JsonProperty("require_onchain_benign_attestation") Boolean requireOnchainBenignAttestation,
            @NotNull @Valid @JsonProperty("candidate_links") List<SnrCandidateLink> candidateLinks
    ) {
    }

    public record CaseMatch(
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("score") double score,
            @JsonProperty("relation") String relation,
            @JsonProperty("shared") List<String> shared,
            @JsonProperty("reasons") List<String> reasons
    ) {
    }

    public record SnrGateResponse(
            @JsonProperty("schema_version") String schemaVersion,
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("gate_decision") String gateDecision,
            @JsonProperty("snr_score") double snrScore,
            @JsonProperty("snr_threshold") double snrThreshold,
            @JsonProperty("sybil_anomaly_score") double sybilAnomalyScore,
            @JsonProperty("unattested_benign_links_rejected") int unattestedBenignLinksRejected,
            @JsonProperty("attested_benign_links_honored") int attestedBenignLinksHonored,
            @JsonProperty("effective_graph_risk") double effectiveGraphRisk,
            @JsonProperty("filtered_matches") List<CaseMatch> filteredMatches,
            @JsonProperty("evaluated_at") Instant evaluatedAt
    ) {
    }

    public record SotaHealthResponse(
            @JsonProperty("status") String status,
            @JsonProperty("service_version") String serviceVersion,
            @JsonProperty("checked_at") Instant checkedAt,
            @JsonProperty("subsystems") Map<String, Map<String, Object>> subsystems
    ) {
    }

    public record GatewayHealthResponse(
            @JsonProperty("gateway_status") String gatewayStatus,
            @JsonProperty("gateway_version") String gatewayVersion,
            @JsonProperty("blockchain_network") String blockchainNetwork,
            @JsonProperty("chain_id") long chainId,
            @JsonProperty("ml_circuit_breaker_state") String mlCircuitBreakerState,
            @JsonProperty("ml_sota_health") SotaHealthResponse mlSotaHealth,
            @JsonProperty("checked_at") Instant checkedAt
    ) {
    }

    public record EscrowAttestationLog(
            @JsonProperty("schema_version") String schemaVersion,
            @JsonProperty("network") String network,
            @JsonProperty("chain_id") long chainId,
            @JsonProperty("contract_address") String contractAddress,
            @JsonProperty("campaign_id") String campaignId,
            @JsonProperty("ai_report_hash") String aiReportHash,
            @JsonProperty("triage_decision") TriageDecision triageDecision,
            @JsonProperty("triage_decision_code") int triageDecisionCode,
            @JsonProperty("risk_score_bps") int riskScoreBps,
            @JsonProperty("attested_at") Instant attestedAt
    ) {
    }
}
