# Moderator Operations Playbook (`v0.2.0`)

## 1. Handling `HUMAN_REVIEW` Campaigns
1. Open the campaign card in the Moderator Console (or Next.js `/campaigns/{id}/verify`).
2. Inspect the monotonic risk breakdown (`image_reuse`, `payment_redirect`, `ocr_mismatch`, `velocity`).
3. Verify hospital admission documents or bKash/bank merchant ownership.

## 2. Issuing HMAC-Signed Benign-Link Attestations
- Never accept unverified social/charity links submitted by campaigners (`SybilGuard` rejects unattested links).
- After verifying an authentic institutional link, generate an HMAC-SHA256 attestation via Spring Boot `HmacAttestationService` with a 24-hour TTL and record its hash on `AasthaMilestoneEscrow.sol` (`registerAttestedBenignLink`).

## 3. Handling `PHARMACIST_REVIEW` & `REJECT_UNREADABLE` Prescriptions
- `CW-ALG v3` routes out-of-vocabulary (OOV) medicine tokens to `PHARMACIST_REVIEW` instead of guessing a wrong brand.
- Blurry or unreadable uploads (`REJECT_UNREADABLE`) trigger an immediate prompt to the campaigner to re-upload a clear photo.

## 4. Escrow Freeze & Donor Refund
- If fraud is confirmed on `AUTO_FLAG` or `HUMAN_REVIEW`, invoke `flagCampaignAndFreeze` on `AasthaMilestoneEscrow.sol` so donors can call `claimRefund()`.
