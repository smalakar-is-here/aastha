package com.aastha.gateway.controller;

import com.aastha.gateway.client.AasthaMlClient;
import com.aastha.gateway.dto.MonceTriDtos.CwAlgRequest;
import com.aastha.gateway.dto.MonceTriDtos.CwAlgResponse;
import com.aastha.gateway.dto.MonceTriDtos.EscrowAttestationLog;
import com.aastha.gateway.dto.MonceTriDtos.GatewayHealthResponse;
import com.aastha.gateway.dto.MonceTriDtos.MonceTriRequest;
import com.aastha.gateway.dto.MonceTriDtos.MonceTriResponse;
import jakarta.validation.Valid;
import java.time.Instant;
import java.util.UUID;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestHeader;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import reactor.core.publisher.Mono;

/**
 * Public gateway REST endpoints for Next.js and mobile clients.
 * Delegates ML inference to {@link AasthaMlClient} and emits structured
 * Polygon Amoy escrow attestation audit logs without persisting raw PII.
 */
@RestController
@RequestMapping("/api/v2")
public class CampaignVerificationController {

    private static final Logger log = LoggerFactory.getLogger(CampaignVerificationController.class);
    private static final String GATEWAY_VERSION = "0.2.0";

    private final AasthaMlClient mlClient;
    private final String blockchainNetwork;
    private final long chainId;
    private final String escrowContractAddress;
    private final boolean attestationLoggingEnabled;

    public CampaignVerificationController(
            AasthaMlClient mlClient,
            @Value("${aastha.blockchain.network:polygon_amoy}") String blockchainNetwork,
            @Value("${aastha.blockchain.chain-id:80002}") long chainId,
            @Value("${aastha.blockchain.escrow-contract-address:0x0000000000000000000000000000000000000000}") String escrowContractAddress,
            @Value("${aastha.blockchain.attestation-logging-enabled:true}") boolean attestationLoggingEnabled
    ) {
        this.mlClient = mlClient;
        this.blockchainNetwork = blockchainNetwork;
        this.chainId = chainId;
        this.escrowContractAddress = escrowContractAddress;
        this.attestationLoggingEnabled = attestationLoggingEnabled;
    }

    @PostMapping("/campaigns/{id}/verify")
    public Mono<ResponseEntity<MonceTriResponse>> verifyCampaign(
            @PathVariable("id") String campaignId,
            @Valid @RequestBody MonceTriRequest request,
            @RequestHeader(value = "X-Request-Id", required = false) String requestIdHeader
    ) {
        String requestId = resolveRequestId(requestIdHeader);
        MonceTriRequest boundRequest = request.withCampaignId(campaignId);

        return mlClient.evaluateMonceTri(boundRequest, requestId)
                .doOnNext(response -> logEscrowAttestation(response, requestId))
                .map(response -> ResponseEntity.ok()
                        .header("X-Request-Id", requestId)
                        .body(response));
    }

    @PostMapping("/prescriptions/verify")
    public Mono<ResponseEntity<CwAlgResponse>> verifyPrescription(
            @Valid @RequestBody CwAlgRequest request,
            @RequestHeader(value = "X-Request-Id", required = false) String requestIdHeader
    ) {
        String requestId = resolveRequestId(requestIdHeader);
        return mlClient.verifyPrescriptionCwAlg(request, requestId)
                .map(response -> ResponseEntity.ok()
                        .header("X-Request-Id", requestId)
                        .body(response));
    }

    @GetMapping("/health")
    public Mono<ResponseEntity<GatewayHealthResponse>> health(
            @RequestHeader(value = "X-Request-Id", required = false) String requestIdHeader
    ) {
        String requestId = resolveRequestId(requestIdHeader);
        return mlClient.checkSotaHealth(requestId)
                .map(mlHealth -> new GatewayHealthResponse(
                        "ok",
                        GATEWAY_VERSION,
                        blockchainNetwork,
                        chainId,
                        mlClient.getCircuitBreakerState(),
                        mlHealth,
                        Instant.now()
                ))
                .map(body -> ResponseEntity.ok()
                        .header("X-Request-Id", requestId)
                        .body(body));
    }

    private void logEscrowAttestation(MonceTriResponse response, String requestId) {
        if (!attestationLoggingEnabled || response == null || response.triageDecision() == null) {
            return;
        }
        EscrowAttestationLog entry = new EscrowAttestationLog(
                GATEWAY_VERSION,
                blockchainNetwork,
                chainId,
                escrowContractAddress,
                response.campaignId(),
                response.aiReportHash(),
                response.triageDecision(),
                response.triageDecision().onChainCode(),
                response.riskScoreBps(),
                response.evaluatedAt() != null ? response.evaluatedAt() : Instant.now()
        );
        log.info("ESCROW_ATTESTATION_LOG requestId={} network={} chainId={} contract={} campaignId={} decision={}({}) riskScoreBps={} aiReportHash={}",
                requestId,
                entry.network(),
                entry.chainId(),
                entry.contractAddress(),
                entry.campaignId(),
                entry.triageDecision(),
                entry.triageDecisionCode(),
                entry.riskScoreBps(),
                entry.aiReportHash());
    }

    private static String resolveRequestId(String headerValue) {
        return (headerValue != null && !headerValue.isBlank())
                ? headerValue.trim()
                : "req_" + UUID.randomUUID();
    }
}
