package com.aastha.gateway.service;

import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;
import java.security.MessageDigest;
import java.time.Duration;
import java.time.Instant;
import java.util.HexFormat;
import javax.crypto.Mac;
import javax.crypto.spec.SecretKeySpec;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;

/**
 * Signs and verifies moderator-approved benign cross-campaign links using HMAC-SHA256.
 *
 * <p>This prevents Sybil rings from diluting fraud scores by injecting unattested
 * fake-benign links into the SNR-Gate case-linking graph: only links carrying a valid
 * moderator HMAC attestation (and optionally anchored on-chain) are treated as benign.
 */
@Service
public class HmacAttestationService {

    private static final String HMAC_ALGORITHM = "HmacSHA256";
    private static final String SHA256_ALGORITHM = "SHA-256";
    private static final String DOMAIN_SEPARATOR = "aastha:v0.2.0:benign-link";
    private static final HexFormat HEX = HexFormat.of();

    private final byte[] secretKeyBytes;
    private final Duration maxClockSkew;

    public HmacAttestationService(
            @Value("${aastha.attestation.hmac-secret}") String hmacSecret,
            @Value("${aastha.attestation.max-clock-skew-seconds:300}") long maxClockSkewSeconds
    ) {
        if (hmacSecret == null || hmacSecret.isBlank()) {
            throw new IllegalArgumentException("AASTHA HMAC attestation secret must not be blank");
        }
        if (maxClockSkewSeconds < 0) {
            throw new IllegalArgumentException("maxClockSkewSeconds must be non-negative");
        }
        this.secretKeyBytes = hmacSecret.getBytes(StandardCharsets.UTF_8);
        this.maxClockSkew = Duration.ofSeconds(maxClockSkewSeconds);
    }

    /**
     * Immutable signed benign-link attestation payload.
     */
    public record BenignLinkAttestation(
            String campaignIdA,
            String campaignIdB,
            String linkPairHash,
            String moderatorId,
            String evidenceHash,
            long issuedAtEpochSeconds,
            String signatureHex
    ) {
    }

    /**
     * Signs a moderator-verified benign link between two campaigns.
     * Campaign IDs are canonicalized lexicographically so (A, B) and (B, A)
     * produce the exact same {@code linkPairHash} and HMAC signature.
     */
    public BenignLinkAttestation signBenignLink(
            String sourceCampaignId,
            String targetCampaignId,
            String moderatorId,
            String evidenceHash,
            Instant issuedAt
    ) {
        String idA = requireNonBlank(sourceCampaignId, "sourceCampaignId");
        String idB = requireNonBlank(targetCampaignId, "targetCampaignId");
        if (idA.equals(idB)) {
            throw new IllegalArgumentException("Benign link must connect two distinct campaigns");
        }
        String modId = requireNonBlank(moderatorId, "moderatorId");
        String evHash = requireNonBlank(evidenceHash, "evidenceHash");
        Instant timestamp = issuedAt != null ? issuedAt : Instant.now();

        String low = idA.compareTo(idB) <= 0 ? idA : idB;
        String high = idA.compareTo(idB) <= 0 ? idB : idA;
        String linkPairHash = computeLinkPairHashHex(low, high);
        long epochSec = timestamp.getEpochSecond();

        String canonicalPayload = buildCanonicalPayload(low, high, modId, evHash, epochSec);
        String signatureHex = computeHmacHex(canonicalPayload);

        return new BenignLinkAttestation(
                low,
                high,
                linkPairHash,
                modId,
                evHash,
                epochSec,
                signatureHex
        );
    }

    /**
     * Verifies the cryptographic HMAC-SHA256 signature and canonical link pair hash
     * using constant-time byte comparison.
     */
    public boolean verifyBenignLink(BenignLinkAttestation attestation) {
        if (attestation == null
                || isBlank(attestation.campaignIdA())
                || isBlank(attestation.campaignIdB())
                || isBlank(attestation.linkPairHash())
                || isBlank(attestation.moderatorId())
                || isBlank(attestation.evidenceHash())
                || isBlank(attestation.signatureHex())) {
            return false;
        }
        if (attestation.campaignIdA().equals(attestation.campaignIdB())) {
            return false;
        }

        String low = attestation.campaignIdA().compareTo(attestation.campaignIdB()) <= 0
                ? attestation.campaignIdA()
                : attestation.campaignIdB();
        String high = attestation.campaignIdA().compareTo(attestation.campaignIdB()) <= 0
                ? attestation.campaignIdB()
                : attestation.campaignIdA();

        String expectedLinkPairHash = computeLinkPairHashHex(low, high);
        if (!constantTimeEquals(expectedLinkPairHash, attestation.linkPairHash())) {
            return false;
        }

        String canonicalPayload = buildCanonicalPayload(
                low,
                high,
                attestation.moderatorId(),
                attestation.evidenceHash(),
                attestation.issuedAtEpochSeconds()
        );
        String expectedSignature = computeHmacHex(canonicalPayload);
        return constantTimeEquals(expectedSignature, attestation.signatureHex());
    }

    /**
     * Verifies both the HMAC signature and freshness within {@code maxAge} (plus configured clock skew).
     */
    public boolean verifyBenignLink(BenignLinkAttestation attestation, Instant now, Duration maxAge) {
        if (!verifyBenignLink(attestation) || now == null || maxAge == null || maxAge.isNegative()) {
            return false;
        }
        Instant issued = Instant.ofEpochSecond(attestation.issuedAtEpochSeconds());
        Instant earliestValid = now.minus(maxAge).minus(maxClockSkew);
        Instant latestValid = now.plus(maxClockSkew);
        return !issued.isBefore(earliestValid) && !issued.isAfter(latestValid);
    }

    /**
     * Computes a deterministic 0x-prefixed 32-byte SHA-256 hash for an unordered campaign pair,
     * compatible with {@code AttestedBenignLink.link_pair_hash} in the v0.2.0 schema.
     */
    public String computeLinkPairHashHex(String campaignIdA, String campaignIdB) {
        String idA = requireNonBlank(campaignIdA, "campaignIdA");
        String idB = requireNonBlank(campaignIdB, "campaignIdB");
        String low = idA.compareTo(idB) <= 0 ? idA : idB;
        String high = idA.compareTo(idB) <= 0 ? idB : idA;

        try {
            MessageDigest digest = MessageDigest.getInstance(SHA256_ALGORITHM);
            byte[] hash = digest.digest((low + ":" + high).getBytes(StandardCharsets.UTF_8));
            return "0x" + HEX.formatHex(hash);
        } catch (GeneralSecurityException ex) {
            throw new IllegalStateException("SHA-256 algorithm unavailable", ex);
        }
    }

    private String buildCanonicalPayload(
            String campaignLow,
            String campaignHigh,
            String moderatorId,
            String evidenceHash,
            long issuedAtEpochSeconds
    ) {
        return String.join("|",
                DOMAIN_SEPARATOR,
                campaignLow,
                campaignHigh,
                moderatorId,
                evidenceHash,
                Long.toString(issuedAtEpochSeconds)
        );
    }

    private String computeHmacHex(String payload) {
        try {
            Mac mac = Mac.getInstance(HMAC_ALGORITHM);
            mac.init(new SecretKeySpec(secretKeyBytes, HMAC_ALGORITHM));
            byte[] raw = mac.doFinal(payload.getBytes(StandardCharsets.UTF_8));
            return HEX.formatHex(raw);
        } catch (GeneralSecurityException ex) {
            throw new IllegalStateException("Failed to compute HMAC-SHA256 signature", ex);
        }
    }

    private static boolean constantTimeEquals(String expected, String provided) {
        byte[] a = expected.getBytes(StandardCharsets.UTF_8);
        byte[] b = provided.getBytes(StandardCharsets.UTF_8);
        return MessageDigest.isEqual(a, b);
    }

    private static String requireNonBlank(String value, String fieldName) {
        if (isBlank(value)) {
            throw new IllegalArgumentException(fieldName + " must not be blank");
        }
        return value.trim();
    }

    private static boolean isBlank(String value) {
        return value == null || value.isBlank();
    }
}
