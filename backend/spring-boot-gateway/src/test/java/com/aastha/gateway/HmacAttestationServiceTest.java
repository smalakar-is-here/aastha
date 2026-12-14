package com.aastha.gateway;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.aastha.gateway.service.HmacAttestationService;
import com.aastha.gateway.service.HmacAttestationService.BenignLinkAttestation;
import java.time.Duration;
import java.time.Instant;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.DisplayName;
import org.junit.jupiter.api.Test;

class HmacAttestationServiceTest {

    private static final String TEST_SECRET = "aastha-test-hmac-secret-key-2026-32bytes";
    private static final String EVIDENCE_HASH =
            "0x9a4f7c2b1e8d6053a2f1c4b7e9d0a3c5f8b1e4d7a0c3f6b9e2d5a8c1f4b7e0d3";

    private HmacAttestationService service;

    @BeforeEach
    void setUp() {
        service = new HmacAttestationService(TEST_SECRET, 300);
    }

    @Test
    @DisplayName("Valid moderator-signed benign link passes verification")
    void validSignaturePassesVerification() {
        Instant issuedAt = Instant.parse("2026-12-14T12:00:00Z");
        BenignLinkAttestation attestation = service.signBenignLink(
                "CMP-2026-0812",
                "CMP-2026-0905",
                "mod-uiu-07",
                EVIDENCE_HASH,
                issuedAt
        );

        assertTrue(service.verifyBenignLink(attestation));
        assertTrue(service.verifyBenignLink(
                attestation,
                issuedAt.plusSeconds(120),
                Duration.ofHours(1)
        ));
        assertTrue(attestation.linkPairHash().startsWith("0x"));
        assertEquals(66, attestation.linkPairHash().length());
    }

    @Test
    @DisplayName("Campaign pair canonicalization is order-independent")
    void campaignOrderDoesNotChangeSignatureOrPairHash() {
        Instant issuedAt = Instant.parse("2026-12-14T12:00:00Z");
        BenignLinkAttestation forward = service.signBenignLink(
                "CMP-2026-0812", "CMP-2026-0905", "mod-uiu-07", EVIDENCE_HASH, issuedAt);
        BenignLinkAttestation reverse = service.signBenignLink(
                "CMP-2026-0905", "CMP-2026-0812", "mod-uiu-07", EVIDENCE_HASH, issuedAt);

        assertEquals(forward.linkPairHash(), reverse.linkPairHash());
        assertEquals(forward.signatureHex(), reverse.signatureHex());
        assertEquals(forward.campaignIdA(), reverse.campaignIdA());
        assertEquals(forward.campaignIdB(), reverse.campaignIdB());
    }

    @Test
    @DisplayName("Forged HMAC signature is rejected")
    void forgedSignatureIsRejected() {
        Instant issuedAt = Instant.parse("2026-12-14T12:00:00Z");
        BenignLinkAttestation valid = service.signBenignLink(
                "CMP-2026-0812", "CMP-2026-0905", "mod-uiu-07", EVIDENCE_HASH, issuedAt);

        String tamperedHex = flipFirstHexChar(valid.signatureHex());
        BenignLinkAttestation forged = new BenignLinkAttestation(
                valid.campaignIdA(),
                valid.campaignIdB(),
                valid.linkPairHash(),
                valid.moderatorId(),
                valid.evidenceHash(),
                valid.issuedAtEpochSeconds(),
                tamperedHex
        );

        assertFalse(service.verifyBenignLink(forged));
    }

    @Test
    @DisplayName("Sybil attacker swapping target campaign ID invalidates signature")
    void tamperedTargetCampaignIsRejected() {
        Instant issuedAt = Instant.parse("2026-12-14T12:00:00Z");
        BenignLinkAttestation valid = service.signBenignLink(
                "CMP-2026-0812", "CMP-2026-0905", "mod-uiu-07", EVIDENCE_HASH, issuedAt);

        String decoyCampaign = "CMP-2026-SYBIL-99";
        BenignLinkAttestation swapped = new BenignLinkAttestation(
                valid.campaignIdA(),
                decoyCampaign,
                service.computeLinkPairHashHex(valid.campaignIdA(), decoyCampaign),
                valid.moderatorId(),
                valid.evidenceHash(),
                valid.issuedAtEpochSeconds(),
                valid.signatureHex()
        );

        assertFalse(service.verifyBenignLink(swapped));
    }

    @Test
    @DisplayName("Attestation signed with a different secret key is rejected")
    void wrongSecretKeyIsRejected() {
        HmacAttestationService rogueService = new HmacAttestationService("attacker-forged-secret-key-9999", 300);
        BenignLinkAttestation rogueAttestation = rogueService.signBenignLink(
                "CMP-2026-0812", "CMP-2026-SYBIL-99", "mod-fake", EVIDENCE_HASH, Instant.now());

        assertFalse(service.verifyBenignLink(rogueAttestation));
    }

    @Test
    @DisplayName("Expired attestation outside maxAge and clock skew is rejected")
    void expiredAttestationIsRejected() {
        Instant issuedAt = Instant.parse("2026-12-14T10:00:00Z");
        BenignLinkAttestation valid = service.signBenignLink(
                "CMP-2026-0812", "CMP-2026-0905", "mod-uiu-07", EVIDENCE_HASH, issuedAt);

        Instant checkTime = issuedAt.plus(Duration.ofHours(2));
        assertFalse(service.verifyBenignLink(valid, checkTime, Duration.ofMinutes(30)));
    }

    @Test
    @DisplayName("Blank secret or self-link throws IllegalArgumentException")
    void invalidInputsThrowIllegalArgumentException() {
        assertThrows(IllegalArgumentException.class, () -> new HmacAttestationService("   ", 300));
        assertThrows(IllegalArgumentException.class, () -> service.signBenignLink(
                "CMP-2026-0812", "CMP-2026-0812", "mod-uiu-07", EVIDENCE_HASH, Instant.now()));
    }

    private static String flipFirstHexChar(String hex) {
        char first = hex.charAt(0);
        char replacement = (first == '0') ? '1' : '0';
        return replacement + hex.substring(1);
    }
}
