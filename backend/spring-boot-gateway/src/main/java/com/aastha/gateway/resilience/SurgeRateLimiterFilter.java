package com.aastha.gateway.resilience;

import java.net.InetSocketAddress;
import java.nio.charset.StandardCharsets;
import java.time.Instant;
import java.util.Iterator;
import java.util.Map;
import java.util.concurrent.ConcurrentHashMap;
import java.util.function.LongSupplier;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.Ordered;
import org.springframework.core.annotation.Order;
import org.springframework.core.io.buffer.DataBuffer;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.server.reactive.ServerHttpRequest;
import org.springframework.http.server.reactive.ServerHttpResponse;
import org.springframework.stereotype.Component;
import org.springframework.web.server.ServerWebExchange;
import org.springframework.web.server.WebFilter;
import org.springframework.web.server.WebFilterChain;
import reactor.core.publisher.Mono;

/**
 * Reactive token-bucket rate limiter protecting {@code /api/v2/*} endpoints during
 * high-volume disaster flood surges (1,000+ campaigns/day) without saturating the
 * downstream FastAPI ML v0.2.0 service.
 *
 * <p>Enforces a two-tier token bucket:
 * <ol>
 *   <li>A per-client bucket keyed by {@code X-Api-Key} or client IP ({@code X-Forwarded-For} / remote host).</li>
 *   <li>A global surge bucket capping aggregate gateway burst traffic.</li>
 * </ol>
 *
 * <p>Requests exceeding either bucket are rejected with HTTP {@code 429 Too Many Requests},
 * a standards-compliant {@code Retry-After} header (in seconds), and a structured JSON body.
 * Health probes ({@code /api/v2/health} and {@code /actuator/*}) bypass rate limiting.
 */
@Component
@Order(Ordered.HIGHEST_PRECEDENCE + 10)
public class SurgeRateLimiterFilter implements WebFilter {

    private static final Logger log = LoggerFactory.getLogger(SurgeRateLimiterFilter.class);

    private static final String PROTECTED_PREFIX = "/api/v2/";
    private static final String HEALTH_PATH = "/api/v2/health";
    private static final String HEADER_RATE_LIMIT = "X-RateLimit-Limit";
    private static final String HEADER_RATE_REMAINING = "X-RateLimit-Remaining";
    private static final String HEADER_API_KEY = "X-Api-Key";
    private static final String HEADER_FORWARDED_FOR = "X-Forwarded-For";
    private static final long STALE_BUCKET_TTL_NANOS = 15L * 60L * 1_000_000_000L; // 15 minutes

    private final boolean enabled;
    private final double perClientCapacity;
    private final double perClientRefillPerSecond;
    private final int maxTrackedClients;
    private final LongSupplier nanoTimeSupplier;
    private final TokenBucket globalBucket;
    private final ConcurrentHashMap<String, TokenBucket> clientBuckets = new ConcurrentHashMap<>();

    @Autowired
    public SurgeRateLimiterFilter(
            @Value("${aastha.rate-limit.enabled:true}") boolean enabled,
            @Value("${aastha.rate-limit.per-client-capacity:60.0}") double perClientCapacity,
            @Value("${aastha.rate-limit.per-client-refill-per-second:2.0}") double perClientRefillPerSecond,
            @Value("${aastha.rate-limit.global-capacity:500.0}") double globalCapacity,
            @Value("${aastha.rate-limit.global-refill-per-second:25.0}") double globalRefillPerSecond,
            @Value("${aastha.rate-limit.max-tracked-clients:10000}") int maxTrackedClients
    ) {
        this(
                enabled,
                perClientCapacity,
                perClientRefillPerSecond,
                globalCapacity,
                globalRefillPerSecond,
                maxTrackedClients,
                System::nanoTime
        );
    }

    /**
     * Package-private constructor allowing deterministic clock injection in unit tests.
     */
    SurgeRateLimiterFilter(
            boolean enabled,
            double perClientCapacity,
            double perClientRefillPerSecond,
            double globalCapacity,
            double globalRefillPerSecond,
            int maxTrackedClients,
            LongSupplier nanoTimeSupplier
    ) {
        if (perClientCapacity <= 0.0 || perClientRefillPerSecond <= 0.0) {
            throw new IllegalArgumentException("Per-client rate-limit capacity and refill rate must be positive");
        }
        if (globalCapacity <= 0.0 || globalRefillPerSecond <= 0.0) {
            throw new IllegalArgumentException("Global rate-limit capacity and refill rate must be positive");
        }
        if (maxTrackedClients <= 0) {
            throw new IllegalArgumentException("maxTrackedClients must be positive");
        }
        this.enabled = enabled;
        this.perClientCapacity = perClientCapacity;
        this.perClientRefillPerSecond = perClientRefillPerSecond;
        this.maxTrackedClients = maxTrackedClients;
        this.nanoTimeSupplier = nanoTimeSupplier != null ? nanoTimeSupplier : System::nanoTime;
        this.globalBucket = new TokenBucket(globalCapacity, globalRefillPerSecond, this.nanoTimeSupplier.getAsLong());
    }

    @Override
    public Mono<Void> filter(ServerWebExchange exchange, WebFilterChain chain) {
        if (!enabled) {
            return chain.filter(exchange);
        }

        String path = exchange.getRequest().getURI().getPath();
        if (!isProtectedPath(path)) {
            return chain.filter(exchange);
        }

        long nowNanos = nanoTimeSupplier.getAsLong();

        // 1. Check global flood-surge bucket first to protect downstream ML GPU/CPU workers.
        ConsumeResult globalDecision = globalBucket.tryConsume(1.0, nowNanos);
        if (!globalDecision.allowed()) {
            log.warn("RATE_LIMIT_EXCEEDED scope=global path={} retryAfterSec={}",
                    path, globalDecision.retryAfterSeconds());
            return writeTooManyRequests(
                    exchange.getResponse(),
                    path,
                    "global_surge_limit",
                    globalDecision.retryAfterSeconds(),
                    (long) globalBucket.capacity
            );
        }

        // 2. Check per-client bucket to prevent single-tenant flood amplification.
        String clientKey = resolveClientKey(exchange.getRequest());
        TokenBucket clientBucket = getOrCreateClientBucket(clientKey, nowNanos);
        ConsumeResult clientDecision = clientBucket.tryConsume(1.0, nowNanos);
        if (!clientDecision.allowed()) {
            // Refund the global token since the request was rejected at the client tier.
            globalBucket.refund(1.0, nowNanos);
            log.warn("RATE_LIMIT_EXCEEDED scope=client clientKey={} path={} retryAfterSec={}",
                    maskClientKey(clientKey), path, clientDecision.retryAfterSeconds());
            return writeTooManyRequests(
                    exchange.getResponse(),
                    path,
                    "client_rate_limit",
                    clientDecision.retryAfterSeconds(),
                    (long) perClientCapacity
            );
        }

        HttpHeaders headers = exchange.getResponse().getHeaders();
        headers.set(HEADER_RATE_LIMIT, Long.toString((long) perClientCapacity));
        headers.set(HEADER_RATE_REMAINING, Long.toString((long) Math.floor(clientDecision.remainingTokens())));
        return chain.filter(exchange);
    }

    /**
     * Evicts idle client buckets older than 15 minutes to keep memory bounded during
     * distributed flood surges.
     */
    public int evictStaleBuckets() {
        long nowNanos = nanoTimeSupplier.getAsLong();
        int removed = 0;
        Iterator<Map.Entry<String, TokenBucket>> it = clientBuckets.entrySet().iterator();
        while (it.hasNext()) {
            Map.Entry<String, TokenBucket> entry = it.next();
            if (entry.getValue().isIdleSince(nowNanos, STALE_BUCKET_TTL_NANOS)) {
                it.remove();
                removed++;
            }
        }
        return removed;
    }

    public int getActiveClientBucketCount() {
        return clientBuckets.size();
    }

    public double getGlobalAvailableTokens() {
        return globalBucket.peekTokens(nanoTimeSupplier.getAsLong());
    }

    private boolean isProtectedPath(String path) {
        if (path == null || !path.startsWith(PROTECTED_PREFIX)) {
            return false;
        }
        return !HEALTH_PATH.equals(path);
    }

    private TokenBucket getOrCreateClientBucket(String clientKey, long nowNanos) {
        TokenBucket existing = clientBuckets.get(clientKey);
        if (existing != null) {
            return existing;
        }
        if (clientBuckets.size() >= maxTrackedClients) {
            evictStaleBuckets();
        }
        return clientBuckets.computeIfAbsent(
                clientKey,
                key -> new TokenBucket(perClientCapacity, perClientRefillPerSecond, nowNanos)
        );
    }

    private static String resolveClientKey(ServerHttpRequest request) {
        String apiKey = request.getHeaders().getFirst(HEADER_API_KEY);
        if (apiKey != null && !apiKey.isBlank()) {
            return "key:" + apiKey.trim();
        }
        String forwardedFor = request.getHeaders().getFirst(HEADER_FORWARDED_FOR);
        if (forwardedFor != null && !forwardedFor.isBlank()) {
            String firstHop = forwardedFor.split(",")[0].trim();
            if (!firstHop.isEmpty()) {
                return "ip:" + firstHop;
            }
        }
        InetSocketAddress remote = request.getRemoteAddress();
        if (remote != null && remote.getAddress() != null) {
            return "ip:" + remote.getAddress().getHostAddress();
        }
        return "ip:unknown";
    }

    private static String maskClientKey(String clientKey) {
        if (clientKey.startsWith("key:") && clientKey.length() > 8) {
            return "key:" + clientKey.substring(4, 8) + "***";
        }
        return clientKey;
    }

    private Mono<Void> writeTooManyRequests(
            ServerHttpResponse response,
            String path,
            String scope,
            long retryAfterSeconds,
            long limit
    ) {
        response.setStatusCode(HttpStatus.TOO_MANY_REQUESTS);
        HttpHeaders headers = response.getHeaders();
        headers.set(HttpHeaders.RETRY_AFTER, Long.toString(retryAfterSeconds));
        headers.set(HEADER_RATE_LIMIT, Long.toString(limit));
        headers.set(HEADER_RATE_REMAINING, "0");
        headers.setContentType(MediaType.APPLICATION_JSON);

        String escapedPath = path.replace("\\", "\\\\").replace("\"", "\\\"");
        String payload = String.format(
                "{\"error\":\"too_many_requests\","
                        + "\"message\":\"AASTHA gateway surge protection active; retry after %d seconds.\","
                        + "\"scope\":\"%s\","
                        + "\"retry_after_seconds\":%d,"
                        + "\"path\":\"%s\","
                        + "\"timestamp\":\"%s\"}",
                retryAfterSeconds,
                scope,
                retryAfterSeconds,
                escapedPath,
                Instant.now()
        );
        DataBuffer buffer = response.bufferFactory().wrap(payload.getBytes(StandardCharsets.UTF_8));
        return response.writeWith(Mono.just(buffer));
    }

    private record ConsumeResult(boolean allowed, double remainingTokens, long retryAfterSeconds) {
    }

    /**
     * Thread-safe, monotonic-clock token bucket with continuous refill.
     */
    private static final class TokenBucket {
        private final double capacity;
        private final double refillPerSecond;
        private double tokens;
        private long lastRefillNanos;
        private long lastAccessNanos;

        private TokenBucket(double capacity, double refillPerSecond, long initialNanos) {
            this.capacity = capacity;
            this.refillPerSecond = refillPerSecond;
            this.tokens = capacity;
            this.lastRefillNanos = initialNanos;
            this.lastAccessNanos = initialNanos;
        }

        synchronized ConsumeResult tryConsume(double requested, long nowNanos) {
            refill(nowNanos);
            lastAccessNanos = nowNanos;
            if (tokens >= requested) {
                tokens -= requested;
                return new ConsumeResult(true, tokens, 0L);
            }
            double deficit = requested - tokens;
            long retryAfterSeconds = Math.max(1L, (long) Math.ceil(deficit / refillPerSecond));
            return new ConsumeResult(false, tokens, retryAfterSeconds);
        }

        synchronized void refund(double amount, long nowNanos) {
            refill(nowNanos);
            tokens = Math.min(capacity, tokens + amount);
        }

        synchronized double peekTokens(long nowNanos) {
            refill(nowNanos);
            return tokens;
        }

        synchronized boolean isIdleSince(long nowNanos, long ttlNanos) {
            return (nowNanos - lastAccessNanos) >= ttlNanos;
        }

        private void refill(long nowNanos) {
            long elapsedNanos = nowNanos - lastRefillNanos;
            if (elapsedNanos <= 0L) {
                return;
            }
            double added = (elapsedNanos / 1_000_000_000.0) * refillPerSecond;
            tokens = Math.min(capacity, tokens + added);
            lastRefillNanos = nowNanos;
        }
    }
}
