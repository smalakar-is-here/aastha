"""Unit tests for v0.3.0 O(|V|+|E|) inductive CollusionGraphAnalyzer.

Verifies:
  (a) Noisy `payment_redirect` edges with `prob < 0.994` are pruned by the SNR gate.
  (b) A 4-campaign shared mule-wallet ring is detected via BFS in <10ms with hub degree >= 3.
  (c) Clean isolated campaigns (including those sharing a hospital) have `ring_risk_score == 0.0`.
  (d) Unattested benign links (Sybil attack) are ignored and do not reduce ring risk.
  (e) Zero raw bKash/Nagad numbers are stored (salted SHA-256 hashes only).
"""
from __future__ import annotations

import time

import pytest

from aastha_ml.case_linking.collusion_graph import (
    CollusionGraphAnalyzer,
    hash_payment_account,
)
from aastha_ml.case_linking.matcher import PAYMENT_REDIRECT_MIN_PROB


def test_snr_gate_prunes_noisy_redirect_edges():
    """(a) Noisy `payment_redirect` edges with prob < 0.994 must be pruned."""
    analyzer = CollusionGraphAnalyzer(hash_salt="test-salt-snr")
    analyzer.add_campaign("camp_a", raw_payment_accounts=["01711000001"], hospital_id="DMCH")
    analyzer.add_campaign("camp_b", raw_payment_accounts=["01711000002"], hospital_id="DMCH")
    analyzer.add_campaign("camp_c", raw_payment_accounts=["01711000003"], hospital_id="Evercare")

    # Below 0.994 threshold -> pruned
    assert analyzer.add_redirect_edge("camp_a", "camp_b", prob=0.9939) is False
    assert analyzer.add_redirect_edge("camp_a", "camp_c", prob=0.85) is False
    assert analyzer.add_redirect_edge("camp_b", "camp_c", prob=0.50) is False

    res = analyzer.analyze()
    assert res.pruned_edge_count == 3
    assert len(res.rings) == 0
    assert res.campaign_risk_scores["camp_a"] == 0.0
    assert res.campaign_risk_scores["camp_b"] == 0.0
    assert res.campaign_risk_scores["camp_c"] == 0.0

    # At or above 0.994 threshold -> accepted and forms a 2-campaign ring
    assert analyzer.add_redirect_edge("camp_a", "camp_b", prob=PAYMENT_REDIRECT_MIN_PROB) is True
    res_after = analyzer.analyze()
    assert len(res_after.rings) == 1
    assert res_after.rings[0].campaign_ids == ("camp_a", "camp_b")
    assert res_after.rings[0].redirect_edge_count == 1
    assert 0.0 < res_after.campaign_risk_scores["camp_a"] <= 1.0
    assert 0.0 < res_after.campaign_risk_scores["camp_b"] <= 1.0
    assert res_after.campaign_risk_scores["camp_c"] == 0.0


def test_four_campaign_shared_mule_wallet_ring_detected_under_10ms():
    """(b) 4-campaign shared mule-wallet ring is detected in <10ms with hub degree == 4."""
    salt = "aastha-prod-salt-v030"
    mule_raw = "01819555666"
    mule_hash = hash_payment_account(mule_raw, salt)

    analyzer = CollusionGraphAnalyzer(hash_salt=salt)
    hospitals = ["DMCH", "BSMMU", "NICRH", "CMCH"]
    for idx, hosp in enumerate(hospitals, start=1):
        analyzer.add_campaign(
            f"ring_camp_{idx}",
            payment_account_hashes=[mule_hash],
            hospital_id=hosp,
        )
    # Add an SNR-gated redirect edge within the ring
    assert analyzer.add_redirect_edge("ring_camp_1", "ring_camp_2", prob=0.997) is True

    t0 = time.perf_counter()
    result = analyzer.analyze()
    elapsed_ms = (time.perf_counter() - t0) * 1000.0

    assert elapsed_ms < 10.0, f"BFS ring detection took {elapsed_ms:.3f}ms (expected <10ms)"
    assert len(result.rings) == 1
    assert len(result.mule_hubs) == 1

    hub = result.mule_hubs[0]
    assert hub.payment_hash == mule_hash
    assert hub.degree == 4
    assert hub.campaign_ids == ("ring_camp_1", "ring_camp_2", "ring_camp_3", "ring_camp_4")

    ring = result.rings[0]
    assert ring.campaign_ids == ("ring_camp_1", "ring_camp_2", "ring_camp_3", "ring_camp_4")
    assert ring.mule_hub_hashes == (mule_hash,)
    assert ring.max_payment_degree == 4
    assert ring.redirect_edge_count == 1
    assert set(ring.hospital_ids) == set(hospitals)
    assert 0.5 < ring.ring_risk_score <= 1.0

    for cid in ring.campaign_ids:
        score = result.campaign_risk_scores[cid]
        assert 0.0 < score <= 1.0
        assert result.campaign_to_ring[cid] == ring.ring_id


def test_clean_isolated_campaigns_have_zero_ring_risk():
    """(c) Clean isolated campaigns (even at the same hospital) have ring_risk_score == 0.0."""
    analyzer = CollusionGraphAnalyzer(hash_salt="clean-salt")
    analyzer.add_campaign("clean_1", raw_payment_accounts=["01712000111"], hospital_id="DMCH")
    analyzer.add_campaign("clean_2", raw_payment_accounts=["01912000222"], hospital_id="DMCH")
    analyzer.add_campaign("clean_3", raw_payment_accounts=["01612000333"], hospital_id="BSMMU")

    result = analyzer.analyze()
    assert len(result.rings) == 0
    assert len(result.mule_hubs) == 0
    assert result.campaign_to_ring == {}
    for cid in ("clean_1", "clean_2", "clean_3"):
        assert result.campaign_risk_scores[cid] == 0.0


def test_unattested_benign_links_do_not_reduce_ring_risk_sybil_immunity():
    """(d) Unattested benign links must be ignored and leave ring_risk_score unchanged."""
    analyzer = CollusionGraphAnalyzer(hash_salt="sybil-salt")
    mule_hash = analyzer.hash_account("01911888999")
    for cid in ("fraud_1", "fraud_2", "fraud_3", "fraud_4"):
        analyzer.add_campaign(cid, payment_account_hashes=[mule_hash], hospital_id="DMCH")
    analyzer.add_redirect_edge("fraud_1", "fraud_2", prob=0.998)

    baseline = analyzer.analyze()
    baseline_scores = dict(baseline.campaign_risk_scores)
    baseline_ring_score = baseline.rings[0].ring_risk_score

    # Sybil attacker floods 20 unattested benign links trying to dilute ring risk
    for i in range(20):
        fake_clean = f"sybil_decoy_{i}"
        analyzer.add_campaign(fake_clean, raw_payment_accounts=[f"01510000{i:03d}"])
        accepted = analyzer.add_benign_link("fraud_1", fake_clean, attested=False)
        assert accepted is False

    after_attack = analyzer.analyze()
    assert after_attack.ignored_unattested_benign_count == 20
    assert after_attack.rings[0].ring_risk_score == baseline_ring_score
    for cid, score in baseline_scores.items():
        assert after_attack.campaign_risk_scores[cid] == score


def test_privacy_rejects_raw_mobile_numbers_as_hashes():
    """Raw bKash/Nagad numbers passed directly as payment_account_hashes must be rejected."""
    analyzer = CollusionGraphAnalyzer(hash_salt="privacy-salt")
    with pytest.raises(ValueError, match="Raw bKash/Nagad"):
        analyzer.add_campaign("bad_camp", payment_account_hashes=["01712345678"])
    with pytest.raises(ValueError, match="Raw bKash/Nagad"):
        analyzer.add_campaign("bad_camp_intl", payment_account_hashes=["+8801812345678"])

    # When passed via raw_payment_accounts, only 64-char SHA-256 hex digest is stored
    raw_num = "01712345678"
    analyzer.add_campaign("safe_camp", raw_payment_accounts=[raw_num])
    res = analyzer.analyze()
    assert res.num_payment_accounts == 1
    stored_hashes = list(analyzer._payment_to_campaigns.keys())
    assert len(stored_hashes) == 1
    assert raw_num not in stored_hashes[0]
    assert len(stored_hashes[0]) == 64
