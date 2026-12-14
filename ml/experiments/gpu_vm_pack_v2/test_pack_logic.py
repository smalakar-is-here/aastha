#!/usr/bin/env python3
"""
Unit-Test Verification Suite for Project AASTHA SOTA GPU/VM Pack v2
===================================================================
Validates all pure-Python / NumPy logic, CLI `--help` parsing, Kaggle kernel
metadata JSON templates, shell runner dry-run, and output JSON schemas without
requiring CUDA or GPU libraries.

Run:
  python3 test_pack_logic.py
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

PACK_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(PACK_DIR))

import kaggle_01_trocr_suffix_lora_cwalg as s01
import kaggle_02_gaz_banglabert_crf_ner as s02
import kaggle_03_dhp_convnext_dinov2 as s03
import vm_04_uiu_e2e_and_real_appeals as s04


class TestScript01TrOCRSuffixCWALG(unittest.TestCase):
    def test_suffix_tail_weighting_math(self):
        # 10 valid tokens + 2 padding tokens
        mask = np.array([[1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 0, 0]], dtype=np.float32)
        # suffix_weight=1.0 must equal uniform weight 1.0 on valid positions
        w1 = s01.compute_suffix_token_weights_np(mask, suffix_weight=1.0, tail_fraction=0.30)
        np.testing.assert_allclose(w1[0, :10], np.ones(10))
        np.testing.assert_allclose(w1[0, 10:], np.zeros(2))

        # suffix_weight=2.0 on last 30% of 10 valid tokens -> last 3 tokens (indices 7,8,9) = 2.0
        w2 = s01.compute_suffix_token_weights_np(mask, suffix_weight=2.0, tail_fraction=0.30)
        np.testing.assert_allclose(w2[0, :7], np.ones(7))
        np.testing.assert_allclose(w2[0, 7:10], np.full(3, 2.0))
        np.testing.assert_allclose(w2[0, 10:], np.zeros(2))

        # Weighted CE must strictly exceed unweighted CE when suffix token losses are higher
        losses = np.array([[0.1] * 7 + [2.0] * 3 + [99.0, 99.0]], dtype=np.float32)
        ce_std = s01.weighted_ce_from_token_losses_np(losses, mask, suffix_weight=1.0)
        ce_suf = s01.weighted_ce_from_token_losses_np(losses, mask, suffix_weight=2.0)
        self.assertGreater(ce_suf, ce_std)
        # Verify padding loss (99.0) has zero effect
        self.assertLess(ce_suf, 2.5)

    def test_linear_weighting_mode(self):
        mask = np.array([[1, 1, 1, 1, 1]], dtype=np.float32)
        w_lin = s01.compute_suffix_token_weights_np(mask, loss_mode="linear", linear_lam=0.5)
        np.testing.assert_allclose(w_lin[0], np.array([1.0, 1.125, 1.25, 1.375, 1.5], dtype=np.float32))

    def test_cwalg_confusion_and_5fold_oof(self):
        lexicon = ["napa", "seclo", "sergel", "monas", "azithromycin", "omeprazole"]
        preds = [
            "secla", "sergal", "monas", "azithromycim", "omeprazola",
            "napa", "secla", "sergal", "noveldrugx", "omeprazola",
        ]
        golds = [
            "seclo", "sergel", "monas", "azithromycin", "omeprazole",
            "napa", "seclo", "sergel", "noveldrugx", "omeprazole",
        ]
        cmap = s01.fit_confusion_cost_matrix(preds, golds, discount_alpha=0.45)
        self.assertTrue(len(cmap) > 0)
        for cost in cmap.values():
            self.assertGreaterEqual(cost, 0.55)
            self.assertLessEqual(cost, 1.0)

        suite = s01.run_5fold_oof_cwalg_evaluation(preds, golds, lexicon, n_folds=5, seed=42)
        self.assertEqual(set(suite.keys()), {"raw_trocr", "unconstrained_snap", "uniform_gate", "cw_alg_5fold_oof"})
        self.assertGreaterEqual(suite["cw_alg_5fold_oof"]["exact_match"], suite["raw_trocr"]["exact_match"])
        self.assertEqual(suite["cw_alg_5fold_oof"]["oov_exact_match"], 1.0)
        self.assertEqual(suite["unconstrained_snap"]["oov_exact_match"], 0.0)
        self.assertGreater(suite["cw_alg_5fold_oof"]["long_drug_n"], 0)


class TestScript02GazBanglaBERTCRF(unittest.TestCase):
    def test_script_detection_and_side_features(self):
        self.assertEqual(s02.detect_script_bucket(["ঢাকা", "মেডিকেল", "কলেজ"]), "bangla")
        self.assertEqual(s02.detect_script_bucket(["Square", "Hospital", "Dhaka"]), "latin")
        self.assertEqual(s02.detect_script_bucket(["ঢাকা", "Medical", "হাসপাতাল", "Dhaka"]), "code_mixed")

        matcher = s02.MedicalGazetteerMatcher({
            "hospital": ["dhaka medical", "square hospital"],
            "diagnosis": ["cancer", "leukemia"],
            "medicine": ["napa", "seclo"],
            "location": ["dhaka"],
        })
        toks = ["Dhaka", "Medical", "cancer", "50000", "৳"]
        feats = s02.build_token_side_features(toks, matcher)
        self.assertEqual(feats.shape, (5, 10))
        self.assertEqual(feats[0, 6], 1.0)
        self.assertEqual(feats[1, 6], 1.0)
        self.assertEqual(feats[2, 7], 1.0)
        self.assertEqual(feats[4, 3], 1.0)

    def test_strict_bio_entity_f1_by_script(self):
        tokens = [
            ["ঢাকা", "মেডিকেল", "ক্যান্সার"],
            ["Square", "Hospital", "Dhaka"],
            ["ঢাকা", "Hospital", "cancer"],
        ]
        golds = [
            ["B-ORG", "I-ORG", "B-DIAG"],
            ["B-ORG", "I-ORG", "B-LOC"],
            ["B-LOC", "B-ORG", "B-DIAG"],
        ]
        preds = [
            ["B-ORG", "I-ORG", "B-DIAG"],  # perfect Bangla
            ["B-ORG", "O", "B-LOC"],       # partial ORG miss -> strict entity miss
            ["B-LOC", "B-ORG", "B-DIAG"],  # perfect Code-Mixed
        ]
        res = s02.compute_strict_entity_f1(preds, golds, tokens)
        self.assertEqual(res["by_script"]["bangla"]["f1"], 1.0)
        self.assertEqual(res["by_script"]["code_mixed"]["f1"], 1.0)
        self.assertLess(res["by_script"]["latin"]["f1"], 1.0)
        self.assertIn("ORG", res["per_entity"])

    def test_viterbi_decode_np(self):
        emissions = np.array([[2.0, 0.0], [0.0, 2.0], [0.0, 2.0]])
        trans = np.array([[0.0, 1.5], [-2.0, 1.0]])
        start = np.array([1.0, -1.0])
        end = np.array([0.0, 0.5])
        path = s02.viterbi_decode_np(emissions, trans, start, end)
        self.assertEqual(path, [0, 1, 1])


class TestScript03DHPConvNeXtDINOv2(unittest.TestCase):
    def test_phash_duplicate_free_split_and_audit(self):
        # 40 samples where pairs (0,1), (2,3), ..., (38,39) are near-duplicates (Hamming == 1)
        hashes = []
        labels = []
        for grp in range(20):
            digest = hashlib.sha256(f"dhp_cluster_{grp}".encode("utf-8")).digest()[:8]
            base_h = int.from_bytes(digest, "big")
            hashes.append(base_h)
            hashes.append(base_h ^ 1)  # Hamming distance 1 -> must stay in same cluster
            lbl = grp % 2
            labels.extend([lbl, lbl])

        cids = s03.cluster_near_duplicates(hashes, hamming_thresh=6)
        self.assertEqual(len(set(cids)), 20)
        for i in range(0, 40, 2):
            self.assertEqual(cids[i], cids[i + 1])

        tr, va, te = s03.group_stratified_split(labels, cids, val_ratio=0.2, test_ratio=0.2, seed=42)
        audit = s03.audit_split_phash_leakage(hashes, tr, va, te, hamming_thresh=6)
        self.assertEqual(audit["total_cross_split_leakage_pairs"], 0)
        self.assertEqual(len(tr) + len(va) + len(te), 40)

    def test_ece_brier_and_temp_scaling(self):
        rng = np.random.RandomState(42)
        y = np.array([0, 1] * 50)
        logits = np.zeros((100, 2), dtype=np.float64)
        for i, yi in enumerate(y):
            noise = rng.normal(0, 2.0)
            logits[i, yi] = 4.0 + noise
            logits[i, 1 - yi] = -4.0 - noise
        t_opt = s03.fit_temperature_scaler_np(logits, y)
        self.assertGreater(t_opt, 0.0)
        cal = s03.compute_ece_mce_brier(s03.softmax_np(logits, t_opt), y, n_bins=15)
        self.assertTrue(0.0 <= cal["ece"] <= 1.0)
        self.assertTrue(0.0 <= cal["brier"] <= 1.0)


class TestScript04VMRunner(unittest.TestCase):
    def test_monce_tri_features_and_constraints(self):
        self.assertEqual(len(s04.MONCE_TRI_CONSTRAINTS), 17)
        self.assertEqual(s04.MONCE_TRI_CONSTRAINTS[-2], -1)  # benign_deg is strictly -1

        rows = [
            {
                "campaign_id": "real_001",
                "language": "bn",
                "risk_score": 0.85,
                "signals": ["DOCUMENT_REUSED"],
                "faults": ["doc_reuse"],
                "matches": [{"campaign_id": "real_002", "relation": "document_reuse", "score": 0.92}],
            },
            {
                "campaign_id": "real_002",
                "language": "en",
                "risk_score": 0.10,
                "signals": [],
                "faults": [],
                "matches": [{"campaign_id": "real_001", "relation": "same_case_consistent", "score": 0.80}],
            },
        ]
        X, y, is_bn, sc = s04.extract_monce_tri_features(rows)
        self.assertEqual(X.shape, (2, 17))
        self.assertEqual(y.tolist(), [1, 0])
        self.assertEqual(is_bn.tolist(), [1, 0])
        self.assertAlmostEqual(sc[0], 0.85)
        self.assertEqual(X[0, 11], 1.0)
        self.assertEqual(X[1, 15], 1.0)

    def test_mondrian_conformal_and_pii_guard(self):
        rng = np.random.RandomState(42)
        cal_y = np.array([0] * 100 + [1] * 100)
        cal_bn = np.array([0, 1] * 100)
        # Overlapping realistic score distributions so q_low < q_upper (giving a HUMAN_REVIEW band)
        cal_p = np.where(cal_y == 1, rng.uniform(0.30, 0.99, 200), rng.uniform(0.01, 0.60, 200))
        thr = s04.fit_mondrian_conformal_thresholds(cal_p, cal_y, cal_bn, alpha=0.03)
        self.assertLess(thr["q_low_approve"], thr["q_upper_bangla"])
        decs = s04.apply_mondrian_3way_triage(np.array([0.95, 0.05, 0.45]), np.array([1, 0, 1]), thr)
        self.assertEqual(decs, ["AUTO_FLAG", "AUTO_APPROVE", "HUMAN_REVIEW"])

        # PII guard must reject forbidden keys
        with self.assertRaises(ValueError):
            s04.assert_zero_pii_output({"safe": 1, "nested": {"bkash": "01700000000"}})
        s04.assert_zero_pii_output({"safe": 1, "metrics": {"auroc": 0.92}})

    def test_latency_summary(self):
        res = s04.summarize_latencies_ms([10.0, 20.0, 30.0, 40.0, 50.0])
        self.assertEqual(res["n_runs"], 5)
        self.assertEqual(res["p50"], 30.0)
        self.assertEqual(res["min"], 10.0)
        self.assertEqual(res["max"], 50.0)


class TestCLITemplatesAndShell(unittest.TestCase):
    def test_all_scripts_cli_help(self):
        scripts = [
            "kaggle_01_trocr_suffix_lora_cwalg.py",
            "kaggle_02_gaz_banglabert_crf_ner.py",
            "kaggle_03_dhp_convnext_dinov2.py",
            "vm_04_uiu_e2e_and_real_appeals.py",
        ]
        for sc in scripts:
            proc = subprocess.run(
                [sys.executable, str(PACK_DIR / sc), "--help"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(proc.returncode, 0, f"{sc} --help failed: {proc.stderr}")
            self.assertIn("usage:", proc.stdout.lower())

    def test_kaggle_kernel_metadata_json_valid(self):
        templates = list((PACK_DIR / "kaggle_kernel_templates").glob("*/kernel-metadata.json"))
        self.assertEqual(len(templates), 3)
        required_keys = {"id", "title", "code_file", "language", "kernel_type", "enable_gpu"}
        for tpl in templates:
            data = json.loads(tpl.read_text(encoding="utf-8"))
            self.assertTrue(required_keys.issubset(data.keys()), f"Missing keys in {tpl}")
            target_py = (tpl.parent / data["code_file"]).resolve()
            self.assertTrue(target_py.exists(), f"code_file does not resolve: {target_py}")

    def test_shell_runner_dry_run(self):
        proc = subprocess.run(
            ["bash", str(PACK_DIR / "run_all_vm.sh"), "--mode", "all", "--dry-run"],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, f"run_all_vm.sh --dry-run failed: {proc.stderr}")
        self.assertIn("vm_04_uiu_e2e_and_real_appeals.py", proc.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
