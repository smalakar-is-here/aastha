package com.aastha.gateway.client;

import com.aastha.gateway.dto.MonceTriDtos.CwAlgRequest;
import com.aastha.gateway.dto.MonceTriDtos.CwAlgResponse;
import com.aastha.gateway.dto.MonceTriDtos.MonceTriRequest;
import com.aastha.gateway.dto.MonceTriDtos.MonceTriResponse;
import com.aastha.gateway.dto.MonceTriDtos.SnrGateRequest;
import com.aastha.gateway.dto.MonceTriDtos.SnrGateResponse;
import com.aastha.gateway.dto.MonceTriDtos.SotaHealthResponse;
import com.aastha.gateway.dto.MonceTriDtos.TriageDecision;
import com.aastha.gateway.dto.MonceTriDtos.VerificationSignal;
import io.github.resilience4j.circuitbreaker.CircuitBreaker;
import io.github.resilience4j.circuitbreaker.CircuitBreakerConfig;
import io.github.resilience4j.reactor.circuitbreaker.operator.CircuitBreakerOperator;
import io.netty.channel.ChannelOption;
import java.time.Duration;
import java.time.Instant;
import java.util.List;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.http.MediaType;
import org.springframework.http.client.reactive.ReactorClientHttpConnector;
import org.springframework.stereotype.Component;
import org.springframework.web.reactive.function.client.WebClient;
import reactor.core.publisher.Mono;
import reactor.netty.http.client.HttpClient;

/**
 * Reactive {@link WebClient} adapter for the AASTHA FastAPI ML v0.2.0 service
 * with Resilience4j circuit-breaker protection and fail-closed fallbacks.
 */
@Component
public class AasthaMlClient {

    private static final Logger log = LoggerFactory.getLogger(AasthaMlClient.class);
    private static final String SCHEMA_VERSION = "0.2.0";
    private static final String ZERO_BYTES32 =
            "0x0000000000000000000000000000000000000000000000000000000000000000";

    private final WebClient webClient;
    private final CircuitBreaker circuitBreaker;
    private final Duration readTimeout;
    private final Duration healthTimeout;

    public AasthaMlClient(
            WebClient.Builder webClientBuilder,
            @Value("${aastha.ml.base-url:http://localhost:8000}") String baseUrl,
            @Value("${aastha.ml.connect-timeout-ms:10000}") int connectTimeoutMs,
            @Value("${aastha.ml.read-timeout-ms:30000}") long readTimeoutMs,
            @Value("${aastha.ml.health-timeout-ms:5000}") long healthTimeoutMs,
            @Value("${aastha.ml.circuit-breaker.failure-rate-threshold:50}") float failureRateThreshold,
            @Value("${aastha.ml.circuit-breaker.sliding-window-size:10}") int slidingWindowSize,
            @Value("${aastha.ml.circuit-breaker.minimum-number-of-calls:5}") int minimumNumberOfCalls,
            @Value("${aastha.ml.circuit-breaker.wait-duration-in-open-state-seconds:30}") long waitDurationSeconds,
            @Value("${aastha.ml.circuit-breaker.permitted-calls-in-half-open-state:3}") int permittedHalfOpenCalls
    ) {
        this.readTimeout = Duration.ofMillis(readTimeoutMs);
        this.healthTimeout = Duration.ofMillis(healthTimeoutMs);

        HttpClient httpClient = HttpClient.create()
                .option(ChannelOption.CONNECT_TIMEOUT_MILLIS, connectTimeoutMs)
                .responseTimeout(this.readTimeout);

        this.webClient = webClientBuilder
                .baseUrl(baseUrl)
                .clientConnector(new ReactorClientHttpConnector(httpClient))
                .build();

        CircuitBreakerConfig cbConfig = CircuitBreakerConfig.custom()
                .failureRateThreshold(failureRateThreshold)
                .slidingWindowSize(slidingWindowSize)
                .minimumNumberOfCalls(minimumNumberOfCalls)
                .waitDurationInOpenState(Duration.ofSeconds(waitDurationSeconds))
                .permittedNumberOfCallsInHalfOpenState(permittedHalfOpenCalls)
                .build();

        this.circuitBreaker = CircuitBreaker.of("aastha-ml-service", cbConfig);
    }

    public Mono<MonceTriResponse> evaluateMonceTri(MonceTriRequest request, String requestId) {
        return webClient.post()
                .uri("/v2/triage/monce-tri")
                .contentType(MediaType.APPLICATION_JSON)
                .header("X-Request-Id", requestId)
                .header("X-Correlation-Id", requestId)
                .bodyValue(request)
                .retrieve()
                .bodyToMono(MonceTriResponse.class)
                .timeout(readTimeout)
                .transformDeferred(CircuitBreakerOperator.of(circuitBreaker))
                .onErrorResume(ex -> {
                    log.warn("MONCE-Tri upstream call failed for campaignId={} requestId={}: {}",
                            request.campaignId(), requestId, ex.getMessage());
                    return Mono.just(fallbackMonceTriResponse(request, ex.getClass().getSimpleName()));
                });
    }

    public Mono<CwAlgResponse> verifyPrescriptionCwAlg(CwAlgRequest request, String requestId) {
        CwAlgRequest normalized = request.withDefaults();
        return webClient.post()
                .uri("/v2/handwriting/cw-alg")
                .contentType(MediaType.APPLICATION_JSON)
                .header("X-Request-Id", requestId)
                .header("X-Correlation-Id", requestId)
                .bodyValue(normalized)
                .retrieve()
                .bodyToMono(CwAlgResponse.class)
                .timeout(readTimeout)
                .transformDeferred(CircuitBreakerOperator.of(circuitBreaker))
                .onErrorResume(ex -> {
                    log.warn("CW-ALG upstream call failed for docId={} requestId={}: {}",
                            normalized.docId(), requestId, ex.getMessage());
                    return Mono.just(fallbackCwAlgResponse(normalized));
                });
    }

    public Mono<SnrGateResponse> evaluateSnrGate(SnrGateRequest request, String requestId) {
        return webClient.post()
                .uri("/v2/case-linking/snr-gate")
                .contentType(MediaType.APPLICATION_JSON)
                .header("X-Request-Id", requestId)
                .header("X-Correlation-Id", requestId)
                .bodyValue(request)
                .retrieve()
                .bodyToMono(SnrGateResponse.class)
                .timeout(healthTimeout)
                .transformDeferred(CircuitBreakerOperator.of(circuitBreaker))
                .onErrorResume(ex -> {
                    log.warn("SNR-Gate upstream call failed for campaignId={} requestId={}: {}",
                            request.campaignId(), requestId, ex.getMessage());
                    return Mono.just(fallbackSnrGateResponse(request));
                });
    }

    public Mono<SotaHealthResponse> checkSotaHealth(String requestId) {
        return webClient.get()
                .uri("/v2/health/sota")
                .header("X-Request-Id", requestId)
                .header("X-Correlation-Id", requestId)
                .retrieve()
                .bodyToMono(SotaHealthResponse.class)
                .timeout(healthTimeout)
                .onErrorResume(ex -> {
                    log.warn("ML SOTA health check failed requestId={}: {}", requestId, ex.getMessage());
                    return Mono.just(fallbackSotaHealthResponse());
                });
    }

    public String getCircuitBreakerState() {
        return circuitBreaker.getState().name();
    }

    /**
     * Fail-closed fallback: routes the campaign to HUMAN_REVIEW so an ML outage
     * never auto-approves an unverified fundraising campaign.
     */
    private MonceTriResponse fallbackMonceTriResponse(MonceTriRequest request, String reason) {
        double alpha = request.conformalAlpha() != null ? request.conformalAlpha() : 0.1;
        VerificationSignal signal = new VerificationSignal(
                "ML_GATEWAY_FALLBACK",
                0.5,
                "ML verification service is temporarily unavailable; routed to human moderator review.",
                "এমএল যাচাইকরণ সেবা সাময়িকভাবে অনুপলব্ধ; মানব মডারেটর পর্যালোচনার জন্য পাঠানো হয়েছে।",
                Map.of("reason", reason, "circuit_state", circuitBreaker.getState().name())
        );
        return new MonceTriResponse(
                SCHEMA_VERSION,
                request.campaignId(),
                TriageDecision.HUMAN_REVIEW,
                0.5,
                5000,
                alpha,
                List.of(TriageDecision.AUTO_APPROVE, TriageDecision.HUMAN_REVIEW, TriageDecision.AUTO_FLAG),
                3,
                true,
                false,
                Map.of(),
                List.of(signal),
                ZERO_BYTES32,
                Map.of("gateway_fallback", SCHEMA_VERSION),
                Instant.now(),
                "Gateway fail-closed fallback response. Do not anchor on-chain; human moderator review is required."
        );
    }

    private CwAlgResponse fallbackCwAlgResponse(CwAlgRequest request) {
        return new CwAlgResponse(
                SCHEMA_VERSION,
                request.docId(),
                request.mode(),
                "",
                "",
                0.0,
                0.0,
                true,
                List.of(),
                List.of(),
                Map.of("gateway_fallback", SCHEMA_VERSION),
                Instant.now(),
                "Prescription OCR service is temporarily unavailable; manual pharmacist verification is required."
        );
    }

    private SnrGateResponse fallbackSnrGateResponse(SnrGateRequest request) {
        double threshold = request.snrThreshold() != null ? request.snrThreshold() : 1.5;
        return new SnrGateResponse(
                SCHEMA_VERSION,
                request.campaignId(),
                "DEFER_REVIEW",
                0.0,
                threshold,
                1.0,
                0,
                0,
                1.0,
                List.of(),
                Instant.now()
        );
    }

    private SotaHealthResponse fallbackSotaHealthResponse() {
        return new SotaHealthResponse(
                "unavailable",
                SCHEMA_VERSION,
                Instant.now(),
                Map.of(
                        "monce_tri", Map.of("ready", false),
                        "cw_alg", Map.of("ready", false),
                        "snr_gate", Map.of("ready", false),
                        "blockchain_oracle", Map.of("ready", false)
                )
        );
    }
}
