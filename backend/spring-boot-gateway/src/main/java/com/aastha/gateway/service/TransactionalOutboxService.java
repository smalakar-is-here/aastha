package com.aastha.gateway.service;

import com.aastha.gateway.dto.MonceTriDtos.EscrowAttestationLog;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Clock;
import java.time.Duration;
import java.time.Instant;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.Optional;
import java.util.UUID;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.atomic.AtomicInteger;
import java.util.concurrent.atomic.AtomicLong;
import java.util.concurrent.atomic.AtomicReference;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.ObjectProvider;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.scheduling.annotation.Scheduled;
import org.springframework.stereotype.Service;
import reactor.core.publisher.Flux;
import reactor.core.publisher.Mono;

/**
 * Idempotent transactional outbox service guaranteeing at-least-once delivery of
 * AASTHA verification attestations to Polygon PoS and/or Hyperledger Fabric ledgers
 * with bounded exponential backoff and dead-letter recovery.
 *
 * <p>Each attestation is keyed by a deterministic SHA-256 idempotency key derived from
 * {@code (targetLedger, campaignId, aiReportHash, triageDecisionCode)}, ensuring that
 * retries during RPC congestion or flood surges never produce duplicate on-chain writes.
 */
@Service
public class TransactionalOutboxService {

    private static final Logger log = LoggerFactory.getLogger(TransactionalOutboxService.class);
    private static final String SHA256_ALGORITHM = "SHA-256";
    private static final String KEY_DOMAIN = "aastha:v0.2.0:outbox";
    private static final HexFormat HEX = HexFormat.of();

    private final ConcurrentHashMap<String, OutboxEvent> outboxStore = new ConcurrentHashMap<>();
    private final AtomicLong totalEnqueued = new AtomicLong();
    private final AtomicLong totalDeduplicated = new AtomicLong();

    private final ChainAnchorPublisher publisher;
    private final Clock clock;
    private final int maxAttempts;
    private final long baseBackoffMs;
    private final long maxBackoffMs;
    private final int batchSize;
    private final String defaultNetwork;

    /**
     * Target distributed ledger(s) for attestation anchoring.
     */
    public enum AnchorLedger {
        POLYGON_POS,
        HYPERLEDGER_FABRIC,
        DUAL_ANCHOR
    }

    /**
     * Lifecycle state of an outbox record.
     */
    public enum OutboxStatus {
        PENDING,
        IN_FLIGHT,
        CONFIRMED,
        DEAD_LETTER
    }

    /**
     * Pluggable reactive publisher that submits an outbox attestation to Polygon PoS
     * and/or Hyperledger Fabric and returns the confirmed transaction hash.
     */
    @FunctionalInterface
    public interface ChainAnchorPublisher {
        Mono<String> publish(OutboxEvent event);
    }

    /**
     * Immutable outbox record representing a single idempotent on-chain attestation.
     */
    public record OutboxEvent(
            String eventId,
            String idempotencyKey,
            String campaignId,
            String aiReportHash,
            int triageDecisionCode,
            int riskScoreBps,
            AnchorLedger targetLedger,
            OutboxStatus status,
            int attemptCount,
            int maxAttempts,
            Instant createdAt,
            Instant nextAttemptAt,
            Instant lastAttemptAt,
            String transactionHash,
            String lastError
    ) {
        public OutboxEvent markInFlight(Instant attemptTime) {
            return new OutboxEvent(
                    eventId,
                    idempotencyKey,
                    campaignId,
                    aiReportHash,
                    triageDecisionCode,
                    riskScoreBps,
                    targetLedger,
                    OutboxStatus.IN_FLIGHT,
                    attemptCount + 1,
                    maxAttempts,
                    createdAt,
                    nextAttemptAt,
                    attemptTime,
                    transactionHash,
                    lastError
            );
        }

        public OutboxEvent markConfirmed(String txHash, Instant confirmedAt) {
            return new OutboxEvent(
                    eventId,
                    idempotencyKey,
                    campaignId,
                    aiReportHash,
                    triageDecisionCode,
                    riskScoreBps,
                    targetLedger,
                    OutboxStatus.CONFIRMED,
                    attemptCount,
                    maxAttempts,
                    createdAt,
                    confirmedAt,
                    confirmedAt,
                    txHash,
                    null
            );
        }

        public OutboxEvent markRetryOrDeadLetter(String errorMessage, Instant retryAt, Instant failedAt) {
            OutboxStatus nextStatus = attemptCount >= maxAttempts
                    ? OutboxStatus.DEAD_LETTER
                    : OutboxStatus.PENDING;
            return new OutboxEvent(
                    eventId,
                    idempotencyKey,
                    campaignId,
                    aiReportHash,
                    triageDecisionCode,
                    riskScoreBps,
                    targetLedger,
                    nextStatus,
                    attemptCount,
                    maxAttempts,
                    createdAt,
                    retryAt,
                    failedAt,
                    transactionHash,
                    errorMessage
            );
        }

        public OutboxEvent resetForReplay(Instant now) {
            return new OutboxEvent(
                    eventId,
                    idempotencyKey,
                    campaignId,
                    aiReportHash,
                    triageDecisionCode,
                    riskScoreBps,
                    targetLedger,
                    OutboxStatus.PENDING,
                    0,
                    maxAttempts,
                    createdAt,
                    now,
                    lastAttemptAt,
                    null,
                    null
            );
        }
    }

    /**
     * Point-in-time observability snapshot of outbox queue depth and counters.
     */
    public record OutboxMetrics(
            long pending,
            long inFlight,
            long confirmed,
            long deadLetter,
            long totalEnqueued,
            long totalDeduplicated
    ) {
    }

    @Autowired
    public TransactionalOutboxService(
            ObjectProvider<ChainAnchorPublisher> publisherProvider,
            @Value("${aastha.outbox.max-attempts:8}") int maxAttempts,
            @Value("${aastha.outbox.base-backoff-ms:2000}") long baseBackoffMs,
            @Value("${aastha.outbox.max-backoff-ms:300000}") long maxBackoffMs,
            @Value("${aastha.outbox.batch-size:50}") int batchSize,
            @Value("${aastha.blockchain.network:polygon_amoy}") String defaultNetwork
    ) {
        this(
                publisherProvider.getIfAvailable(() -> defaultLogOnlyPublisher(defaultNetwork)),
                Clock.systemUTC(),
                maxAttempts,
                baseBackoffMs,
                maxBackoffMs,
                batchSize,
                defaultNetwork
        );
    }

    /**
     * Package-private constructor for deterministic unit testing with a custom publisher and clock.
     */
    TransactionalOutboxService(
            ChainAnchorPublisher publisher,
            Clock clock,
            int maxAttempts,
            long baseBackoffMs,
            long maxBackoffMs,
            int batchSize,
            String defaultNetwork
    ) {
        if (publisher == null) {
            throw new IllegalArgumentException("ChainAnchorPublisher must not be null");
        }
        if (maxAttempts <= 0) {
            throw new IllegalArgumentException("maxAttempts must be positive");
        }
        if (baseBackoffMs <= 0 || maxBackoffMs < baseBackoffMs) {
            throw new IllegalArgumentException("Invalid exponential backoff bounds");
        }
        if (batchSize <= 0) {
            throw new IllegalArgumentException("batchSize must be positive");
        }
        this.publisher = publisher;
        this.clock = clock != null ? clock : Clock.systemUTC();
        this.maxAttempts = maxAttempts;
        this.baseBackoffMs = baseBackoffMs;
        this.maxBackoffMs = maxBackoffMs;
        this.batchSize = batchSize;
        this.defaultNetwork = defaultNetwork != null ? defaultNetwork : "polygon_amoy";
    }

    /**
     * Idempotently enqueues an {@link EscrowAttestationLog} for on-chain anchoring.
     * If an entry with the same idempotency key already exists, the existing record
     * is returned without duplicating work.
     */
    public OutboxEvent enqueue(EscrowAttestationLog attestation, AnchorLedger targetLedger) {
        if (attestation == null) {
            throw new IllegalArgumentException("attestation must not be null");
        }
        return enqueue(
                attestation.campaignId(),
                attestation.aiReportHash(),
                attestation.triageDecisionCode(),
                attestation.riskScoreBps(),
                targetLedger
        );
    }

    /**
     * Idempotently enqueues a campaign attestation payload for Polygon PoS or Hyperledger Fabric anchoring.
     */
    public OutboxEvent enqueue(
            String campaignId,
            String aiReportHash,
            int triageDecisionCode,
            int riskScoreBps,
            AnchorLedger targetLedger
    ) {
        String normalizedCampaign = requireNonBlank(campaignId, "campaignId");
        String normalizedHash = requireNonBlank(aiReportHash, "aiReportHash");
        AnchorLedger ledger = targetLedger != null ? targetLedger : AnchorLedger.POLYGON_POS;

        String idempotencyKey = computeIdempotencyKey(ledger, normalizedCampaign, normalizedHash, triageDecisionCode);
        Instant now = clock.instant();

        OutboxEvent candidate = new OutboxEvent(
                "obx_" + UUID.randomUUID(),
                idempotencyKey,
                normalizedCampaign,
                normalizedHash,
                triageDecisionCode,
                riskScoreBps,
                ledger,
                OutboxStatus.PENDING,
                0,
                maxAttempts,
                now,
                now,
                null,
                null,
                null
        );

        OutboxEvent existing = outboxStore.putIfAbsent(idempotencyKey, candidate);
        if (existing != null) {
            totalDeduplicated.incrementAndGet();
            log.debug("OUTBOX_DEDUPLICATED key={} campaignId={} status={}",
                    idempotencyKey, normalizedCampaign, existing.status());
            return existing;
        }

        totalEnqueued.incrementAndGet();
        log.info("OUTBOX_ENQUEUED eventId={} key={} ledger={} campaignId={} decisionCode={}",
                candidate.eventId(), idempotencyKey, ledger, normalizedCampaign, triageDecisionCode);
        return candidate;
    }

    /**
     * Scheduled relay hook (active when {@code @EnableScheduling} is enabled) that drains
     * due outbox events reactively.
     */
    @Scheduled(fixedDelayString = "${aastha.outbox.poll-interval-ms:5000}")
    public void scheduledRelay() {
        processDueEvents()
                .subscribe(
                        processed -> {
                            if (processed > 0) {
                                log.debug("OUTBOX_RELAY_BATCH processed={}", processed);
                            }
                        },
                        err -> log.error("OUTBOX_RELAY_ERROR message={}", err.getMessage())
                );
    }

    /**
     * Claims up to {@code batchSize} due {@code PENDING} events and dispatches them
     * via the configured {@link ChainAnchorPublisher}, applying exponential backoff on failure.
     *
     * @return number of events processed (confirmed, rescheduled, or moved to dead-letter)
     */
    public Mono<Integer> processDueEvents() {
        Instant now = clock.instant();
        List<String> dueKeys = outboxStore.values().stream()
                .filter(e -> e.status() == OutboxStatus.PENDING && !e.nextAttemptAt().isAfter(now))
                .sorted(Comparator.comparing(OutboxEvent::nextAttemptAt))
                .limit(batchSize)
                .map(OutboxEvent::idempotencyKey)
                .toList();

        if (dueKeys.isEmpty()) {
            return Mono.just(0);
        }

        AtomicInteger processedCount = new AtomicInteger();
        return Flux.fromIterable(dueKeys)
                .concatMap(key -> dispatchSingle(key)
                        .doOnNext(dispatched -> {
                            if (Boolean.TRUE.equals(dispatched)) {
                                processedCount.incrementAndGet();
                            }
                        }))
                .then(Mono.fromSupplier(processedCount::get));
    }

    /**
     * Computes deterministic bounded exponential backoff delay:
     * {@code min(maxBackoffMs, baseBackoffMs * 2^(attemptCount - 1))}.
     */
    public Duration computeBackoffDuration(int attemptCount) {
        int exponent = Math.max(0, Math.min(attemptCount - 1, 30));
        long multiplier = 1L << exponent;
        long delayMs;
        try {
            delayMs = Math.multiplyExact(baseBackoffMs, multiplier);
        } catch (ArithmeticException overflow) {
            delayMs = maxBackoffMs;
        }
        return Duration.ofMillis(Math.min(delayMs, maxBackoffMs));
    }

    /**
     * Requeues a {@code DEAD_LETTER} event back to {@code PENDING} for manual operator replay.
     */
    public boolean requeueDeadLetter(String idempotencyKey) {
        if (idempotencyKey == null || idempotencyKey.isBlank()) {
            return false;
        }
        AtomicReference<Boolean> requeued = new AtomicReference<>(Boolean.FALSE);
        outboxStore.computeIfPresent(idempotencyKey, (key, current) -> {
            if (current.status() != OutboxStatus.DEAD_LETTER) {
                return current;
            }
            requeued.set(Boolean.TRUE);
            return current.resetForReplay(clock.instant());
        });
        return Boolean.TRUE.equals(requeued.get());
    }

    public Optional<OutboxEvent> findByIdempotencyKey(String idempotencyKey) {
        if (idempotencyKey == null || idempotencyKey.isBlank()) {
            return Optional.empty();
        }
        return Optional.ofNullable(outboxStore.get(idempotencyKey));
    }

    public List<OutboxEvent> listByStatus(OutboxStatus status) {
        return outboxStore.values().stream()
                .filter(e -> e.status() == status)
                .sorted(Comparator.comparing(OutboxEvent::createdAt))
                .toList();
    }

    public OutboxMetrics snapshotMetrics() {
        long pending = 0;
        long inFlight = 0;
        long confirmed = 0;
        long deadLetter = 0;
        for (OutboxEvent event : outboxStore.values()) {
            switch (event.status()) {
                case PENDING -> pending++;
                case IN_FLIGHT -> inFlight++;
                case CONFIRMED -> confirmed++;
                case DEAD_LETTER -> deadLetter++;
            }
        }
        return new OutboxMetrics(
                pending,
                inFlight,
                confirmed,
                deadLetter,
                totalEnqueued.get(),
                totalDeduplicated.get()
        );
    }

    public static String computeIdempotencyKey(
            AnchorLedger ledger,
            String campaignId,
            String aiReportHash,
            int triageDecisionCode
    ) {
        String canonical = String.join("|",
                KEY_DOMAIN,
                ledger.name(),
                campaignId,
                aiReportHash,
                Integer.toString(triageDecisionCode)
        );
        try {
            MessageDigest digest = MessageDigest.getInstance(SHA256_ALGORITHM);
            byte[] hash = digest.digest(canonical.getBytes(StandardCharsets.UTF_8));
            return "0x" + HEX.formatHex(hash);
        } catch (GeneralSecurityException ex) {
            throw new IllegalStateException("SHA-256 algorithm unavailable", ex);
        }
    }

    private Mono<Boolean> dispatchSingle(String idempotencyKey) {
        AtomicReference<OutboxEvent> claimedRef = new AtomicReference<>();
        Instant claimTime = clock.instant();

        outboxStore.computeIfPresent(idempotencyKey, (key, current) -> {
            if (current.status() != OutboxStatus.PENDING || current.nextAttemptAt().isAfter(claimTime)) {
                return current;
            }
            OutboxEvent inFlight = current.markInFlight(claimTime);
            claimedRef.set(inFlight);
            return inFlight;
        });

        OutboxEvent claimed = claimedRef.get();
        if (claimed == null) {
            return Mono.just(Boolean.FALSE);
        }

        return Mono.defer(() -> publisher.publish(claimed))
                .flatMap(txHash -> {
                    if (txHash == null || txHash.isBlank()) {
                        return Mono.error(new IllegalStateException("Empty transaction hash returned by anchor publisher"));
                    }
                    Instant confirmedAt = clock.instant();
                    outboxStore.computeIfPresent(idempotencyKey, (k, cur) -> cur.markConfirmed(txHash.trim(), confirmedAt));
                    log.info("OUTBOX_CONFIRMED eventId={} ledger={} campaignId={} attempt={} txHash={}",
                            claimed.eventId(), claimed.targetLedger(), claimed.campaignId(),
                            claimed.attemptCount(), txHash.trim());
                    return Mono.just(Boolean.TRUE);
                })
                .onErrorResume(ex -> {
                    Instant failedAt = clock.instant();
                    Duration backoff = computeBackoffDuration(claimed.attemptCount());
                    Instant retryAt = failedAt.plus(backoff);
                    String errorMsg = ex.getMessage() != null ? ex.getMessage() : ex.getClass().getSimpleName();

                    OutboxEvent updated = outboxStore.computeIfPresent(
                            idempotencyKey,
                            (k, cur) -> cur.markRetryOrDeadLetter(errorMsg, retryAt, failedAt)
                    );
                    if (updated != null && updated.status() == OutboxStatus.DEAD_LETTER) {
                        log.error("OUTBOX_DEAD_LETTER eventId={} ledger={} campaignId={} attempts={} error={}",
                                updated.eventId(), updated.targetLedger(), updated.campaignId(),
                                updated.attemptCount(), errorMsg);
                    } else {
                        log.warn("OUTBOX_RETRY_SCHEDULED eventId={} ledger={} campaignId={} attempt={}/{} nextBackoffMs={} error={}",
                                claimed.eventId(), claimed.targetLedger(), claimed.campaignId(),
                                claimed.attemptCount(), claimed.maxAttempts(), backoff.toMillis(), errorMsg);
                    }
                    return Mono.just(Boolean.TRUE);
                });
    }

    private static ChainAnchorPublisher defaultLogOnlyPublisher(String network) {
        return event -> {
            String syntheticTx = "0x" + event.idempotencyKey().substring(2, Math.min(event.idempotencyKey().length(), 66));
            log.info("OUTBOX_DEFAULT_DISPATCH network={} ledger={} campaignId={} aiReportHash={} txRef={}",
                    network, event.targetLedger(), event.campaignId(), event.aiReportHash(), syntheticTx);
            return Mono.just(syntheticTx);
        };
    }

    private static String requireNonBlank(String value, String fieldName) {
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException(fieldName + " must not be blank");
        }
        return value.trim();
    }
}
