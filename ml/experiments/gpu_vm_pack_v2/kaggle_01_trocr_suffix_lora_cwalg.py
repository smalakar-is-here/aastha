#!/usr/bin/env python3
"""
Project AASTHA — Kaggle / H200 GPU Script 01 (v2)
=================================================
Multi-Seed Suffix-Weighted LoRA-TrOCR + 5-Fold OOF CW-ALG on RxHandBD.

Author: Swagotam Malakar (Department of Computer Science and Engineering,
        United International University, Dhaka 1212, Bangladesh)
Date:   2026-12-14

Architecture & Objectives (aligned with proposal.md RQ3/RQ4 & CLAUDE_VM_EXECUTION_BRIEF.md):
  1. Fine-tunes `microsoft/trocr-small-handwritten` or `microsoft/trocr-base-handwritten`
     with PEFT LoRA adapters on RxHandBD (4,017 / 446 / 1,115 zero-overlap split).
  2. Applies custom Position/Suffix-Weighted Cross-Entropy Loss:
       - `suffix_tail` mode (default): upweights the last 30% of valid decoder tokens
         by configurable `suffix_weight` in {1.0, 1.5, 2.0} to target the 37.6%
         cursive brand-suffix error cliff.
       - `linear` mode (proposal.md §5.2): w_t = 1 + lam * (t / T), lam in {0.0, 0.25, 0.50}.
  3. Runs 3 independent seeds (default: 42, 1337, 2026) with bf16/fp16 mixed precision.
  4. Performs automatic 5-fold Out-of-Fold (OOF) CW-ALG (Confusion-Weighted Adaptive
     Lexicon Gating with second-best margin guard) post-processing evaluation,
     comparing Raw TrOCR, Unconstrained Snapping, Uniform Gating, and CW-ALG across:
       - Overall test set
       - In-vocabulary vs. OOV (38.65% OOV split)
       - Long-drug (>= 7 characters) exact match & CER/WER (pre-registered RQ4 target)
  5. Exports complete reproducibility metadata and per-seed + mean/std metrics to
     `trocr_suffix_lora_results.json`.

Usage:
  python3 kaggle_01_trocr_suffix_lora_cwalg.py \
      --data_dir /kaggle/input/rxhandbd \
      --model_name microsoft/trocr-small-handwritten \
      --suffix_weight 1.5 \
      --seeds 42 1337 2026 \
      --precision bf16 \
      --out trocr_suffix_lora_results.json
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
import os
import platform
import random
import statistics
import subprocess
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np


# =============================================================================
# 1. Pure-Python / NumPy Core Logic (Testable Without CUDA / PyTorch)
# =============================================================================

def compute_suffix_token_weights_np(
    valid_mask: np.ndarray,
    suffix_weight: float = 1.5,
    tail_fraction: float = 0.30,
    loss_mode: str = "suffix_tail",
    linear_lam: float = 0.5,
) -> np.ndarray:
    """
    Compute per-token loss weights for a batch of decoder label masks.

    Args:
        valid_mask: Binary float array of shape (B, T), 1.0 for non-ignored tokens,
                    0.0 for padding/ignore_index (-100).
        suffix_weight: Weight multiplier for the last `tail_fraction` of valid tokens
                       when `loss_mode == "suffix_tail"`. Standard CE = 1.0.
        tail_fraction: Fraction of each sequence's valid length treated as suffix (default 0.30).
        loss_mode: "suffix_tail" (last 30% upweighted by suffix_weight) or
                   "linear" (w_t = 1 + linear_lam * (t / L)).
        linear_lam: Slope lambda for linear mode (proposal.md §5.2).

    Returns:
        Float32 weight matrix of shape (B, T), zeroed on masked positions.
    """
    mask = np.asarray(valid_mask, dtype=np.float32)
    if mask.ndim != 2:
        raise ValueError(f"Expected 2D valid_mask (B, T), got shape {mask.shape}")
    if suffix_weight < 1.0:
        raise ValueError(f"suffix_weight must be >= 1.0, got {suffix_weight}")
    if not (0.0 < tail_fraction <= 1.0):
        raise ValueError(f"tail_fraction must be in (0, 1], got {tail_fraction}")

    bsz, seq_len = mask.shape
    weights = np.zeros((bsz, seq_len), dtype=np.float32)

    for b in range(bsz):
        valid_idx = np.flatnonzero(mask[b] > 0.5)
        n_valid = len(valid_idx)
        if n_valid == 0:
            continue
        if loss_mode == "suffix_tail":
            # Last `tail_fraction` of valid tokens (at least 1 token if n_valid > 0)
            tail_count = max(1, int(math.ceil(n_valid * tail_fraction)))
            tail_start_pos = n_valid - tail_count
            w_row = np.ones(n_valid, dtype=np.float32)
            w_row[tail_start_pos:] = float(suffix_weight)
            weights[b, valid_idx] = w_row
        elif loss_mode == "linear":
            positions = np.arange(n_valid, dtype=np.float32)
            denom = max(float(n_valid - 1), 1.0)
            w_row = 1.0 + float(linear_lam) * (positions / denom)
            weights[b, valid_idx] = w_row
        else:
            raise ValueError(f"Unsupported loss_mode: {loss_mode}")

    return weights


def weighted_ce_from_token_losses_np(
    token_losses: np.ndarray,
    valid_mask: np.ndarray,
    suffix_weight: float = 1.5,
    tail_fraction: float = 0.30,
    loss_mode: str = "suffix_tail",
    linear_lam: float = 0.5,
) -> float:
    """Pure-NumPy reference implementation of normalized suffix-weighted cross-entropy."""
    weights = compute_suffix_token_weights_np(
        valid_mask=valid_mask,
        suffix_weight=suffix_weight,
        tail_fraction=tail_fraction,
        loss_mode=loss_mode,
        linear_lam=linear_lam,
    )
    denom = float(np.sum(weights))
    if denom <= 0.0:
        return 0.0
    return float(np.sum(np.asarray(token_losses, dtype=np.float32) * weights) / denom)


def levenshtein_distance(a: str, b: str) -> int:
    """Standard character-level Levenshtein edit distance."""
    if a == b:
        return 0
    la, lb = len(a), len(b)
    if la == 0:
        return lb
    if lb == 0:
        return la
    prev = list(range(lb + 1))
    for i, ca in enumerate(a, 1):
        curr = [i] + [0] * lb
        for j, cb in enumerate(b, 1):
            cost = 0 if ca == cb else 1
            curr[j] = min(prev[j] + 1, curr[j - 1] + 1, prev[j - 1] + cost)
        prev = curr
    return prev[lb]


def levenshtein_substitutions(pred: str, gold: str) -> List[Tuple[str, str]]:
    """
    Align `pred` and `gold` via Levenshtein DP backtrace and return
    all character substitution pairs (pred_char, gold_char).
    """
    m, n = len(pred), len(gold)
    dp = [[0] * (n + 1) for _ in range(m + 1)]
    for i in range(m + 1):
        dp[i][0] = i
    for j in range(n + 1):
        dp[0][j] = j
    for i in range(1, m + 1):
        for j in range(1, n + 1):
            cost = 0 if pred[i - 1] == gold[j - 1] else 1
            dp[i][j] = min(dp[i - 1][j] + 1, dp[i][j - 1] + 1, dp[i - 1][j - 1] + cost)

    subs: List[Tuple[str, str]] = []
    i, j = m, n
    while i > 0 or j > 0:
        if i > 0 and j > 0:
            cost = 0 if pred[i - 1] == gold[j - 1] else 1
            if dp[i][j] == dp[i - 1][j - 1] + cost:
                if cost == 1:
                    subs.append((pred[i - 1], gold[j - 1]))
                i -= 1
                j -= 1
                continue
        if i > 0 and dp[i][j] == dp[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    return subs


def fit_confusion_cost_matrix(
    preds: Sequence[str],
    golds: Sequence[str],
    discount_alpha: float = 0.45,
) -> Dict[Tuple[str, str], float]:
    """
    Estimate character substitution costs from training-fold predictions:
        W(c1, c2) = 1 - alpha * log(1 + cnt(c1, c2)) / log(1 + cnt_max)
    Yields costs in [1 - alpha, 1.0] (default [0.55, 1.0], proposal.md §5.2).
    """
    counts: Counter = Counter()
    for p, g in zip(preds, golds):
        pl, gl = p.strip().lower(), g.strip().lower()
        if pl == gl:
            continue
        for c1, c2 in levenshtein_substitutions(pl, gl):
            counts[(c1, c2)] += 1
    if not counts:
        return {}
    max_cnt = max(counts.values())
    log_denom = math.log1p(max_cnt)
    if log_denom <= 0.0:
        return {}
    return {
        pair: round(1.0 - discount_alpha * (math.log1p(cnt) / log_denom), 6)
        for pair, cnt in counts.items()
    }


def weighted_levenshtein(
    a: str,
    b: str,
    cost_map: Optional[Dict[Tuple[str, str], float]] = None,
) -> float:
    """Confusion-weighted Levenshtein distance."""
    if a == b:
        return 0.0
    la, lb = len(a), len(b)
    if la == 0:
        return float(lb)
    if lb == 0:
        return float(la)
    cmap = cost_map or {}
    prev = [float(j) for j in range(lb + 1)]
    for i, ca in enumerate(a, 1):
        curr = [float(i)] + [0.0] * lb
        for j, cb in enumerate(b, 1):
            sc = 0.0 if ca == cb else cmap.get((ca, cb), 1.0)
            curr[j] = min(prev[j] + 1.0, curr[j - 1] + 1.0, prev[j - 1] + sc)
        prev = curr
    return prev[lb]


def apply_lexicon_postproc(
    preds: Sequence[str],
    lexicon: Sequence[str],
    mode: str = "cw_alg",
    cost_map: Optional[Dict[Tuple[str, str], float]] = None,
    delta: float = 0.25,
    gamma: float = 0.05,
) -> List[str]:
    """
    Apply lexicon post-processing to OCR predictions.

    Modes:
      - "raw": identity (lowercase stripped).
      - "unconstrained_snap": always snap to closest lexicon entry (uniform Levenshtein).
      - "uniform_gate": snap iff 0 < d_uniform(p, w1) <= delta and (d2 - d1) >= gamma.
      - "cw_alg": snap iff 0 < d_W(p, w1) <= delta and (d2 - d1) >= gamma using confusion costs.
    """
    lex_list = sorted({w.strip().lower() for w in lexicon if w and w.strip()})
    if mode == "raw" or not lex_list:
        return [p.strip().lower() for p in preds]

    use_cmap = cost_map if mode == "cw_alg" else None
    outputs: List[str] = []

    for p in preds:
        pl = p.strip().lower()
        if not pl:
            outputs.append(pl)
            continue
        best_d1, best_w1 = float("inf"), pl
        best_d2 = float("inf")
        for w in lex_list:
            denom = max(len(pl), len(w), 1)
            if use_cmap is not None:
                d = weighted_levenshtein(pl, w, use_cmap) / denom
            else:
                d = levenshtein_distance(pl, w) / denom
            if d < best_d1:
                best_d2 = best_d1
                best_d1 = d
                best_w1 = w
            elif d < best_d2:
                best_d2 = d

        if mode == "unconstrained_snap":
            outputs.append(best_w1)
        elif mode in ("uniform_gate", "cw_alg"):
            if 0.0 < best_d1 <= delta and (best_d2 - best_d1) >= gamma:
                outputs.append(best_w1)
            else:
                outputs.append(pl)
        else:
            raise ValueError(f"Unknown post-processing mode: {mode}")
    return outputs


def evaluate_ocr_predictions(
    preds: Sequence[str],
    golds: Sequence[str],
    train_lexicon: Sequence[str],
    long_drug_min_chars: int = 7,
) -> Dict[str, float]:
    """
    Compute CER, WER, Exact Match overall, In-Vocab vs. OOV, and Long-Drug (>=7 chars).
    """
    lex_set = {w.strip().lower() for w in train_lexicon if w and w.strip()}

    def _subset_metrics(pairs: List[Tuple[str, str]]) -> Dict[str, float]:
        if not pairs:
            return {"n": 0, "exact_match": 0.0, "cer": 0.0, "wer": 0.0}
        em_hits = 0
        total_char_ed = 0
        total_chars = 0
        total_word_ed = 0
        total_words = 0
        for p, g in pairs:
            pl, gl = p.strip().lower(), g.strip().lower()
            if pl == gl:
                em_hits += 1
            total_char_ed += levenshtein_distance(pl, gl)
            total_chars += max(len(gl), 1)
            pw, gw = pl.split(), gl.split()
            # Word-level edit distance
            if pw != gw:
                m, n = len(pw), len(gw)
                dp = list(range(n + 1))
                for i in range(1, m + 1):
                    curr = [i] + [0] * n
                    for j in range(1, n + 1):
                        curr[j] = min(
                            dp[j] + 1,
                            curr[j - 1] + 1,
                            dp[j - 1] + (0 if pw[i - 1] == gw[j - 1] else 1),
                        )
                    dp = curr
                total_word_ed += dp[n]
            total_words += max(len(gw), 1)
        n = len(pairs)
        return {
            "n": n,
            "exact_match": round(em_hits / n, 6),
            "cer": round(total_char_ed / max(total_chars, 1), 6),
            "wer": round(total_word_ed / max(total_words, 1), 6),
        }

    all_pairs = list(zip(preds, golds))
    iv_pairs = [(p, g) for p, g in all_pairs if g.strip().lower() in lex_set]
    oov_pairs = [(p, g) for p, g in all_pairs if g.strip().lower() not in lex_set]
    long_pairs = [(p, g) for p, g in all_pairs if len(g.strip()) >= long_drug_min_chars]

    overall = _subset_metrics(all_pairs)
    iv = _subset_metrics(iv_pairs)
    oov = _subset_metrics(oov_pairs)
    long_m = _subset_metrics(long_pairs)

    return {
        "n_total": overall["n"],
        "exact_match": overall["exact_match"],
        "cer": overall["cer"],
        "wer": overall["wer"],
        "oov_rate": round(len(oov_pairs) / max(len(all_pairs), 1), 6),
        "iv_exact_match": iv["exact_match"],
        "iv_cer": iv["cer"],
        "oov_exact_match": oov["exact_match"],
        "oov_cer": oov["cer"],
        "long_drug_n": long_m["n"],
        "long_drug_exact_match": long_m["exact_match"],
        "long_drug_cer": long_m["cer"],
    }


def run_5fold_oof_cwalg_evaluation(
    raw_preds: Sequence[str],
    golds: Sequence[str],
    train_lexicon: Sequence[str],
    n_folds: int = 5,
    delta: float = 0.25,
    gamma: float = 0.05,
    discount_alpha: float = 0.45,
    seed: int = 42,
) -> Dict[str, Dict[str, float]]:
    """
    Leakage-free 5-fold OOF CW-ALG evaluation on test predictions:
    For each fold k, fit the confusion cost matrix strictly on the other (n_folds - 1)
    folds and apply CW-ALG to fold k. Also evaluates Raw, Unconstrained Snap, and Uniform Gate.
    """
    n = len(raw_preds)
    if n == 0:
        raise ValueError("Cannot run 5-fold OOF CW-ALG on empty predictions.")
    effective_folds = min(n_folds, n)
    rng = np.random.RandomState(seed)
    indices = np.arange(n)
    rng.shuffle(indices)
    fold_ids = np.zeros(n, dtype=int)
    for idx_pos, sample_idx in enumerate(indices):
        fold_ids[sample_idx] = idx_pos % effective_folds

    oof_cwalg_preds = [""] * n
    for f in range(effective_folds):
        tr_idx = [i for i in range(n) if fold_ids[i] != f]
        va_idx = [i for i in range(n) if fold_ids[i] == f]
        cmap = fit_confusion_cost_matrix(
            [raw_preds[i] for i in tr_idx],
            [golds[i] for i in tr_idx],
            discount_alpha=discount_alpha,
        )
        fold_out = apply_lexicon_postproc(
            [raw_preds[i] for i in va_idx],
            train_lexicon,
            mode="cw_alg",
            cost_map=cmap,
            delta=delta,
            gamma=gamma,
        )
        for sample_i, pred_i in zip(va_idx, fold_out):
            oof_cwalg_preds[sample_i] = pred_i

    raw_clean = apply_lexicon_postproc(raw_preds, train_lexicon, mode="raw")
    unconstrained = apply_lexicon_postproc(raw_preds, train_lexicon, mode="unconstrained_snap")
    uniform_gate = apply_lexicon_postproc(
        raw_preds, train_lexicon, mode="uniform_gate", delta=delta, gamma=gamma
    )

    return {
        "raw_trocr": evaluate_ocr_predictions(raw_clean, golds, train_lexicon),
        "unconstrained_snap": evaluate_ocr_predictions(unconstrained, golds, train_lexicon),
        "uniform_gate": evaluate_ocr_predictions(uniform_gate, golds, train_lexicon),
        "cw_alg_5fold_oof": evaluate_ocr_predictions(oof_cwalg_preds, golds, train_lexicon),
    }


def aggregate_seed_metrics(per_seed_dicts: List[Dict[str, float]]) -> Dict[str, Dict[str, float]]:
    """Aggregate numeric metrics across seeds into mean and std."""
    if not per_seed_dicts:
        return {}
    keys = [k for k, v in per_seed_dicts[0].items() if isinstance(v, (int, float))]
    summary: Dict[str, Dict[str, float]] = {}
    for k in keys:
        vals = [float(d[k]) for d in per_seed_dicts]
        summary[k] = {
            "mean": round(statistics.mean(vals), 6),
            "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
        }
    return summary


def collect_reproducibility_metadata() -> Dict[str, object]:
    """Capture exact environment, git SHA, and GPU/CPU metadata per CLAUDE_VM_EXECUTION_BRIEF."""
    meta: Dict[str, object] = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy_version": np.__version__,
    }
    try:
        sha = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
        meta["git_sha"] = sha
    except Exception:
        meta["git_sha"] = "unavailable"

    for pkg in ("torch", "transformers", "peft", "accelerate"):
        try:
            mod = __import__(pkg)
            meta[f"{pkg}_version"] = getattr(mod, "__version__", "unknown")
        except ImportError:
            meta[f"{pkg}_version"] = "not_installed"

    try:
        import torch
        meta["cuda_available"] = bool(torch.cuda.is_available())
        if torch.cuda.is_available():
            meta["gpu_name"] = torch.cuda.get_device_name(0)
            meta["gpu_vram_gb"] = round(torch.cuda.get_device_properties(0).total_memory / (1024**3), 2)
    except ImportError:
        meta["cuda_available"] = False
    return meta


# =============================================================================
# 2. GPU Training Pipeline (PyTorch + Transformers + PEFT LoRA)
# =============================================================================

def load_rxhandbd_split(csv_path: Path, data_dir: Path) -> List[Tuple[Path, str]]:
    """
    Load RxHandBD CSV split. Accepts columns (image, label) or (filename, text)
    or (image_path, medicine_name).
    """
    rows: List[Tuple[Path, str]] = []
    with csv_path.open("r", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        if not reader.fieldnames:
            raise ValueError(f"Empty CSV header in {csv_path}")
        img_col = next((c for c in ("image", "image_path", "filename", "path") if c in reader.fieldnames), None)
        lbl_col = next((c for c in ("label", "text", "medicine_name", "ground_truth") if c in reader.fieldnames), None)
        if img_col is None or lbl_col is None:
            raise ValueError(f"Could not find image/label columns in {csv_path}: {reader.fieldnames}")
        for r in reader:
            p = Path(r[img_col])
            if not p.is_absolute():
                p = data_dir / p
            rows.append((p, str(r[lbl_col]).strip()))
    return rows


def train_and_evaluate_single_seed(args: argparse.Namespace, seed: int, suffix_weight: float) -> Dict[str, object]:
    """Full PyTorch + LoRA TrOCR training and evaluation loop for one seed."""
    import torch
    import torch.nn as nn
    from PIL import Image
    from torch.utils.data import DataLoader, Dataset
    from transformers import (
        TrOCRProcessor,
        VisionEncoderDecoderModel,
        get_cosine_schedule_with_warmup,
    )
    from peft import LoraConfig, get_peft_model

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_bf16 = args.precision == "bf16" and torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    use_fp16 = (args.precision == "fp16" or (args.precision == "bf16" and not use_bf16)) and torch.cuda.is_available()
    amp_dtype = torch.bfloat16 if use_bf16 else (torch.float16 if use_fp16 else torch.float32)

    data_dir = Path(args.data_dir)
    train_rows = load_rxhandbd_split(data_dir / args.train_csv, data_dir)
    val_rows = load_rxhandbd_split(data_dir / args.val_csv, data_dir)
    test_rows = load_rxhandbd_split(data_dir / args.test_csv, data_dir)
    train_lexicon = [lbl for _, lbl in train_rows]

    processor = TrOCRProcessor.from_pretrained(args.model_name)
    model = VisionEncoderDecoderModel.from_pretrained(args.model_name)
    model.config.decoder_start_token_id = processor.tokenizer.cls_token_id
    model.config.pad_token_id = processor.tokenizer.pad_token_id
    model.config.vocab_size = model.config.decoder.vocab_size
    model.config.max_length = args.max_target_len
    model.config.early_stopping = True
    model.config.no_repeat_ngram_size = 3
    model.config.num_beams = args.num_beams

    # Apply LoRA to attention projections (compatible with both small & base TrOCR)
    lora_cfg = LoraConfig(
        r=args.lora_r,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        target_modules=["q_proj", "v_proj", "query", "value"],
        bias="none",
    )
    model = get_peft_model(model, lora_cfg)
    model.to(device)

    class RxHandDataset(Dataset):
        def __init__(self, items: List[Tuple[Path, str]]):
            self.items = items

        def __len__(self) -> int:
            return len(self.items)

        def __getitem__(self, idx: int) -> Dict[str, object]:
            img_path, label = self.items[idx]
            image = Image.open(img_path).convert("RGB")
            pixel_values = processor(image, return_tensors="pt").pixel_values.squeeze(0)
            labels = processor.tokenizer(
                label,
                padding="max_length",
                max_length=args.max_target_len,
                truncation=True,
            ).input_ids
            labels = [t if t != processor.tokenizer.pad_token_id else -100 for t in labels]
            return {
                "pixel_values": pixel_values,
                "labels": torch.tensor(labels, dtype=torch.long),
                "text": label,
            }

    train_loader = DataLoader(
        RxHandDataset(train_rows),
        batch_size=args.batch_size,
        shuffle=True,
        num_workers=args.num_workers,
        pin_memory=torch.cuda.is_available(),
    )
    val_loader = DataLoader(
        RxHandDataset(val_rows),
        batch_size=args.eval_batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=torch.cuda.is_available(),
    )
    test_loader = DataLoader(
        RxHandDataset(test_rows),
        batch_size=args.eval_batch_size,
        shuffle=False,
        num_workers=args.num_workers,
        pin_memory=torch.cuda.is_available(),
    )

    def torch_suffix_weighted_ce(logits: torch.Tensor, labels: torch.Tensor) -> torch.Tensor:
        bsz, seq_len, vocab = logits.shape
        loss_flat = nn.functional.cross_entropy(
            logits.reshape(-1, vocab),
            labels.reshape(-1),
            ignore_index=-100,
            reduction="none",
        ).reshape(bsz, seq_len)
        mask = (labels != -100).float()
        weights = torch.zeros_like(mask)
        for b in range(bsz):
            valid_idx = torch.nonzero(mask[b] > 0.5, as_tuple=False).squeeze(-1)
            n_valid = int(valid_idx.numel())
            if n_valid == 0:
                continue
            if args.loss_mode == "suffix_tail":
                tail_count = max(1, int(math.ceil(n_valid * args.tail_fraction)))
                w_row = torch.ones(n_valid, device=logits.device, dtype=torch.float32)
                w_row[n_valid - tail_count :] = float(suffix_weight)
                weights[b, valid_idx] = w_row
            else:
                pos = torch.arange(n_valid, device=logits.device, dtype=torch.float32)
                denom = max(float(n_valid - 1), 1.0)
                weights[b, valid_idx] = 1.0 + float(args.linear_lam) * (pos / denom)
        return (loss_flat * weights).sum() / weights.sum().clamp(min=1.0)

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    total_steps = max(len(train_loader) * args.epochs, 1)
    scheduler = get_cosine_schedule_with_warmup(
        optimizer,
        num_warmup_steps=int(0.1 * total_steps),
        num_training_steps=total_steps,
    )
    scaler = torch.cuda.amp.GradScaler(enabled=use_fp16)

    @torch.no_grad()
    def predict_loader(loader: DataLoader) -> Tuple[List[str], List[str]]:
        model.eval()
        preds, golds = [], []
        for batch in loader:
            pv = batch["pixel_values"].to(device)
            with torch.cuda.amp.autocast(enabled=(use_bf16 or use_fp16), dtype=amp_dtype):
                gen_ids = model.generate(pixel_values=pv, max_new_tokens=args.max_target_len)
            decoded = processor.batch_decode(gen_ids, skip_special_tokens=True)
            preds.extend(decoded)
            golds.extend(batch["text"])
        return preds, golds

    best_val_cer = float("inf")
    best_state = None
    t0 = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        running_loss = 0.0
        for batch in train_loader:
            optimizer.zero_grad(set_to_none=True)
            pv = batch["pixel_values"].to(device)
            labels = batch["labels"].to(device)
            with torch.cuda.amp.autocast(enabled=(use_bf16 or use_fp16), dtype=amp_dtype):
                outputs = model(pixel_values=pv, labels=labels)
                loss = torch_suffix_weighted_ce(outputs.logits, labels)
            if use_fp16:
                scaler.scale(loss).backward()
                scaler.unscale_(optimizer)
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
            scheduler.step()
            running_loss += float(loss.item())

        val_preds, val_golds = predict_loader(val_loader)
        val_metrics = evaluate_ocr_predictions(val_preds, val_golds, train_lexicon)
        if val_metrics["cer"] < best_val_cer:
            best_val_cer = val_metrics["cer"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        print(
            f"[Seed {seed} | sw={suffix_weight} | Ep {epoch:02d}/{args.epochs}] "
            f"loss={running_loss / max(len(train_loader), 1):.4f} "
            f"val_cer={val_metrics['cer']:.4f} val_em={val_metrics['exact_match']:.4f}"
        )

    if best_state is not None:
        model.load_state_dict(best_state)

    val_preds, val_golds = predict_loader(val_loader)
    test_preds, test_golds = predict_loader(test_loader)

    val_eval = evaluate_ocr_predictions(val_preds, val_golds, train_lexicon)
    test_cwalg_suite = run_5fold_oof_cwalg_evaluation(
        raw_preds=test_preds,
        golds=test_golds,
        train_lexicon=train_lexicon,
        n_folds=5,
        delta=args.cwalg_delta,
        gamma=args.cwalg_gamma,
        seed=seed,
    )

    return {
        "seed": seed,
        "suffix_weight": suffix_weight,
        "train_seconds": round(time.time() - t0, 2),
        "val_raw": val_eval,
        "test_postproc_suite": test_cwalg_suite,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Project AASTHA v2: Suffix-Weighted LoRA-TrOCR + 5-Fold OOF CW-ALG on RxHandBD"
    )
    ap.add_argument(
        "--model_name",
        default="microsoft/trocr-small-handwritten",
        choices=["microsoft/trocr-small-handwritten", "microsoft/trocr-base-handwritten"],
        help="Pretrained TrOCR backbone.",
    )
    ap.add_argument("--data_dir", required=True, help="Root directory containing RxHandBD splits.")
    ap.add_argument("--train_csv", default="train.csv")
    ap.add_argument("--val_csv", default="val.csv")
    ap.add_argument("--test_csv", default="test.csv")
    ap.add_argument("--seeds", nargs="+", type=int, default=[42, 1337, 2026])
    ap.add_argument(
        "--suffix_weight",
        type=float,
        default=1.5,
        help="Weight for last 30%% of decoder tokens (recommended sweep: 1.0, 1.5, 2.0).",
    )
    ap.add_argument(
        "--sweep_suffix_weights",
        nargs="+",
        type=float,
        default=None,
        help="Optional list of suffix weights to sweep sequentially (e.g. 1.0 1.5 2.0).",
    )
    ap.add_argument("--tail_fraction", type=float, default=0.30, help="Fraction of suffix tokens to upweight.")
    ap.add_argument("--loss_mode", choices=["suffix_tail", "linear"], default="suffix_tail")
    ap.add_argument("--linear_lam", type=float, default=0.5, help="Slope lambda if --loss_mode linear.")
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--batch_size", type=int, default=16)
    ap.add_argument("--eval_batch_size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=5e-5)
    ap.add_argument("--weight_decay", type=float, default=0.01)
    ap.add_argument("--lora_r", type=int, default=16)
    ap.add_argument("--lora_alpha", type=int, default=32)
    ap.add_argument("--lora_dropout", type=float, default=0.1)
    ap.add_argument("--max_target_len", type=int, default=32)
    ap.add_argument("--num_beams", type=int, default=4)
    ap.add_argument("--precision", choices=["bf16", "fp16", "fp32"], default="bf16")
    ap.add_argument("--cwalg_delta", type=float, default=0.25)
    ap.add_argument("--cwalg_gamma", type=float, default=0.05)
    ap.add_argument("--num_workers", type=int, default=2)
    ap.add_argument("--out", default="trocr_suffix_lora_results.json")
    return ap


def main() -> None:
    args = build_arg_parser().parse_args()
    weights_to_run = args.sweep_suffix_weights if args.sweep_suffix_weights else [args.suffix_weight]

    all_configs: Dict[str, object] = {}
    for sw in weights_to_run:
        seed_runs = [train_and_evaluate_single_seed(args, seed=s, suffix_weight=sw) for s in args.seeds]
        summary_by_decoder: Dict[str, object] = {}
        for mode in ("raw_trocr", "unconstrained_snap", "uniform_gate", "cw_alg_5fold_oof"):
            summary_by_decoder[mode] = aggregate_seed_metrics(
                [r["test_postproc_suite"][mode] for r in seed_runs]
            )
        all_configs[f"suffix_weight_{sw:.2f}"] = {
            "suffix_weight": sw,
            "per_seed": seed_runs,
            "val_raw_summary": aggregate_seed_metrics([r["val_raw"] for r in seed_runs]),
            "test_summary": summary_by_decoder,
        }

    payload = {
        "experiment": "AASTHA_TrOCR_Suffix_LoRA_CWALG_v2",
        "model_name": args.model_name,
        "loss_mode": args.loss_mode,
        "tail_fraction": args.tail_fraction,
        "seeds": args.seeds,
        "cwalg_params": {"delta": args.cwalg_delta, "gamma": args.cwalg_gamma, "folds": 5},
        "reproducibility": collect_reproducibility_metadata(),
        "results": all_configs,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote TrOCR Suffix-LoRA + CW-ALG results to {out_path}")


if __name__ == "__main__":
    main()
