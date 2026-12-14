#!/usr/bin/env python3
"""
Project AASTHA — Kaggle / H200 GPU Script 03 (v2)
=================================================
Multi-Seed ConvNeXt-tiny vs. DINOv2-small (`timm`) on DHP Document Authenticity &
Handwriting Classification with Perceptual-Hash Duplicate-Free Split Enforcement
and ECE / Brier Calibration Export.

Author: Swagotam Malakar (Department of Computer Science and Engineering,
        United International University, Dhaka 1212, Bangladesh)
Date:   2026-12-14

Key Features:
  1. Computes 64-bit perceptual dHash/pHash directly in NumPy/PIL (no external
     `imagehash` dependency) and clusters near-duplicates within Hamming distance
     `--phash_hamming_thresh` (default: 6) using Union-Find.
  2. Enforces strictly zero cross-split perceptual-hash leakage by splitting at the
     duplicate-cluster level (group-stratified train/val/test) and asserting
     `cross_split_leakage_pairs == 0`.
  3. Trains and compares `convnext_tiny.fb_in22k_ft_in1k` vs.
     `vit_small_patch14_dinov2.lvd142m` via `timm` across 3 seeds (42, 1337, 2026)
     with bf16/fp16 mixed precision.
  4. Computes raw and validation-temperature-scaled calibration metrics:
     Expected Calibration Error (15-bin ECE), Maximum Calibration Error (MCE),
     Brier Score, Accuracy, Macro-F1, and AUROC -> `dhp_vision_sota_results.json`.

Usage:
  python3 kaggle_03_dhp_convnext_dinov2.py \
      --data_dir /kaggle/input/dhp-dataset \
      --models convnext_tiny.fb_in22k_ft_in1k vit_small_patch14_dinov2.lvd142m \
      --seeds 42 1337 2026 \
      --out dhp_vision_sota_results.json
"""

from __future__ import annotations

import argparse
import csv
import datetime
import json
import math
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
# 1. Pure-NumPy Perceptual Hashing, Duplicate-Free Splitting & Calibration Math
# =============================================================================

def compute_dhash64_from_gray_array(gray_8x9: np.ndarray) -> int:
    """
    Compute 64-bit difference hash (dHash) from an (8, 9) float/uint8 grayscale matrix.
    Each bit encodes whether pixel[r, c] > pixel[r, c+1].
    """
    arr = np.asarray(gray_8x9, dtype=np.float32)
    if arr.shape != (8, 9):
        raise ValueError(f"Expected shape (8, 9), got {arr.shape}")
    diff = arr[:, :-1] > arr[:, 1:]
    bits = diff.flatten()
    h = 0
    for b in bits:
        h = (h << 1) | int(bool(b))
    return int(h)


def compute_image_dhash64(image_path: Path) -> int:
    """Load an image via PIL, resize to 9x8 grayscale, and compute 64-bit dHash."""
    from PIL import Image

    with Image.open(image_path) as img:
        gray = img.convert("L").resize((9, 8), Image.Resampling.BILINEAR)
        arr = np.asarray(gray, dtype=np.float32)
    return compute_dhash64_from_gray_array(arr)


def hamming_distance64(h1: int, h2: int) -> int:
    """Exact bit-level Hamming distance between two 64-bit integers."""
    return int((int(h1) ^ int(h2)).bit_count())


def cluster_near_duplicates(hashes: Sequence[int], hamming_thresh: int = 6) -> List[int]:
    """
    Cluster indices whose 64-bit perceptual hashes are within `hamming_thresh`
    using Union-Find. Returns canonical cluster_id per sample.
    """
    n = len(hashes)
    parent = list(range(n))

    def find(x: int) -> int:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a: int, b: int) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            if ra < rb:
                parent[rb] = ra
            else:
                parent[ra] = rb

    # Group exact hash matches in O(N) first to shrink pairwise comparisons
    exact_groups: Dict[int, List[int]] = defaultdict(list)
    for idx, h in enumerate(hashes):
        exact_groups[int(h)].append(idx)

    reps: List[Tuple[int, int]] = []
    for h_val, idxs in exact_groups.items():
        first = idxs[0]
        for other in idxs[1:]:
            union(first, other)
        reps.append((first, h_val))

    # Pairwise check on unique hash representatives
    m = len(reps)
    if hamming_thresh > 0:
        for i in range(m):
            idx_i, hi = reps[i]
            for j in range(i + 1, m):
                idx_j, hj = reps[j]
                if hamming_distance64(hi, hj) <= hamming_thresh:
                    union(idx_i, idx_j)

    return [find(i) for i in range(n)]


def group_stratified_split(
    labels: Sequence[int],
    cluster_ids: Sequence[int],
    val_ratio: float = 0.15,
    test_ratio: float = 0.15,
    seed: int = 42,
) -> Tuple[List[int], List[int], List[int]]:
    """
    Split dataset indices into train/val/test while keeping every perceptual-hash
    duplicate cluster strictly inside a single split (zero cross-split leakage).
    """
    rng = random.Random(seed)
    clusters: Dict[int, List[int]] = defaultdict(list)
    for idx, cid in enumerate(cluster_ids):
        clusters[cid].append(idx)

    # Group clusters by majority label for stratified assignment
    by_class: Dict[int, List[List[int]]] = defaultdict(list)
    for cid, members in clusters.items():
        maj_label = Counter(labels[m] for m in members).most_common(1)[0][0]
        by_class[maj_label].append(members)

    train_idx, val_idx, test_idx = [], [], []
    for _, grp_list in sorted(by_class.items()):
        rng.shuffle(grp_list)
        total_c = sum(len(g) for g in grp_list)
        target_test = int(round(total_c * test_ratio))
        target_val = int(round(total_c * val_ratio))

        cur_test, cur_val = 0, 0
        for g in grp_list:
            if cur_test < target_test and (len(grp_list) >= 3 or cur_test == 0):
                test_idx.extend(g)
                cur_test += len(g)
            elif cur_val < target_val and (len(grp_list) >= 2 or cur_val == 0):
                val_idx.extend(g)
                cur_val += len(g)
            else:
                train_idx.extend(g)

    return sorted(train_idx), sorted(val_idx), sorted(test_idx)


def audit_split_phash_leakage(
    hashes: Sequence[int],
    train_idx: Sequence[int],
    val_idx: Sequence[int],
    test_idx: Sequence[int],
    hamming_thresh: int = 6,
) -> Dict[str, int]:
    """Verify zero near-duplicate pairs cross between train, val, and test splits."""
    def _count_cross(a_idx: Sequence[int], b_idx: Sequence[int]) -> int:
        a_hashes = list({int(hashes[i]) for i in a_idx})
        b_hashes = list({int(hashes[j]) for j in b_idx})
        leaks = 0
        for ha in a_hashes:
            for hb in b_hashes:
                if hamming_distance64(ha, hb) <= hamming_thresh:
                    leaks += 1
        return leaks

    tr_va = _count_cross(train_idx, val_idx)
    tr_te = _count_cross(train_idx, test_idx)
    va_te = _count_cross(val_idx, test_idx)
    return {
        "train_val_leakage_pairs": tr_va,
        "train_test_leakage_pairs": tr_te,
        "val_test_leakage_pairs": va_te,
        "total_cross_split_leakage_pairs": tr_va + tr_te + va_te,
    }


def softmax_np(logits: np.ndarray, temperature: float = 1.0) -> np.ndarray:
    """Numerically stable softmax with temperature scaling."""
    scaled = np.asarray(logits, dtype=np.float64) / max(float(temperature), 1e-6)
    shifted = scaled - np.max(scaled, axis=-1, keepdims=True)
    exps = np.exp(shifted)
    return exps / np.sum(exps, axis=-1, keepdims=True)


def compute_ece_mce_brier(
    probs: np.ndarray,
    y_true: Sequence[int],
    n_bins: int = 15,
) -> Dict[str, float]:
    """
    Compute Expected Calibration Error (ECE), Maximum Calibration Error (MCE),
    and multiclass/binary Brier score.
    """
    p = np.asarray(probs, dtype=np.float64)
    y = np.asarray(y_true, dtype=np.int64)
    n, num_classes = p.shape

    # Multiclass Brier score (reduces to standard binary Brier when C=2 via mean or sum;
    # for binary C=2 we report standard binary Brier = mean((p1 - y)^2), else multiclass mean sum)
    if num_classes == 2:
        brier = float(np.mean((p[:, 1] - y.astype(np.float64)) ** 2))
    else:
        one_hot = np.zeros_like(p)
        one_hot[np.arange(n), y] = 1.0
        brier = float(np.mean(np.sum((p - one_hot) ** 2, axis=1)))

    confidences = np.max(p, axis=1)
    preds = np.argmax(p, axis=1)
    accuracies = (preds == y).astype(np.float64)

    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    ece = 0.0
    mce = 0.0
    for b in range(n_bins):
        lo, hi = bin_edges[b], bin_edges[b + 1]
        if b == 0:
            in_bin = (confidences >= lo) & (confidences <= hi)
        else:
            in_bin = (confidences > lo) & (confidences <= hi)
        cnt = int(np.sum(in_bin))
        if cnt == 0:
            continue
        acc_b = float(np.mean(accuracies[in_bin]))
        conf_b = float(np.mean(confidences[in_bin]))
        gap = abs(acc_b - conf_b)
        ece += (cnt / n) * gap
        if gap > mce:
            mce = gap

    return {
        "ece": round(ece, 6),
        "mce": round(mce, 6),
        "brier": round(brier, 6),
        "accuracy": round(float(np.mean(accuracies)), 6),
    }


def fit_temperature_scaler_np(val_logits: np.ndarray, val_labels: Sequence[int]) -> float:
    """
    Grid + golden-section search for optimal post-hoc temperature T > 0 minimizing
    validation NLL (zero external optimizer dependency, deterministic).
    """
    y = np.asarray(val_labels, dtype=np.int64)
    n = len(y)

    def nll(temp: float) -> float:
        p = softmax_np(val_logits, temperature=temp)
        p_true = np.clip(p[np.arange(n), y], 1e-12, 1.0)
        return float(-np.mean(np.log(p_true)))

    grid = np.linspace(0.25, 5.0, 96)
    best_t = float(min(grid, key=nll))
    # Fine local refinement around best_t
    lo, hi = max(0.05, best_t - 0.15), best_t + 0.15
    fine_grid = np.linspace(lo, hi, 61)
    best_t = float(min(fine_grid, key=nll))
    return round(best_t, 6)


def compute_macro_f1_np(y_true: Sequence[int], y_pred: Sequence[int], num_classes: int) -> float:
    yt = np.asarray(y_true, dtype=np.int64)
    yp = np.asarray(y_pred, dtype=np.int64)
    f1s = []
    for c in range(num_classes):
        tp = int(np.sum((yt == c) & (yp == c)))
        fp = int(np.sum((yt != c) & (yp == c)))
        fn = int(np.sum((yt == c) & (yp != c)))
        denom = 2 * tp + fp + fn
        f1s.append((2.0 * tp / denom) if denom > 0 else 0.0)
    return round(float(np.mean(f1s)), 6)


def collect_reproducibility_metadata() -> Dict[str, object]:
    meta: Dict[str, object] = {
        "timestamp_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "python_version": sys.version.split()[0],
        "platform": platform.platform(),
        "numpy_version": np.__version__,
    }
    try:
        meta["git_sha"] = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True
        ).strip()
    except Exception:
        meta["git_sha"] = "unavailable"
    for pkg in ("torch", "timm", "sklearn"):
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
    except ImportError:
        meta["cuda_available"] = False
    return meta


# =============================================================================
# 2. Dataset Discovery & PyTorch + timm Training Loop
# =============================================================================

def discover_dhp_dataset(data_dir: Path, manifest_csv: Optional[str] = None) -> Tuple[List[Path], List[int], List[str]]:
    """
    Load DHP dataset either from a manifest CSV (image,label) or ImageFolder layout.
    """
    paths: List[Path] = []
    raw_labels: List[str] = []

    if manifest_csv and (data_dir / manifest_csv).exists():
        with (data_dir / manifest_csv).open("r", encoding="utf-8") as f:
            reader = csv.DictReader(f)
            img_col = next(c for c in ("image", "image_path", "filename", "path") if c in reader.fieldnames)
            lbl_col = next(c for c in ("label", "class", "target") if c in reader.fieldnames)
            for row in reader:
                p = Path(row[img_col])
                if not p.is_absolute():
                    p = data_dir / p
                paths.append(p)
                raw_labels.append(str(row[lbl_col]).strip())
    else:
        exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp", ".tif", ".tiff"}
        for cls_dir in sorted(d for d in data_dir.iterdir() if d.is_dir()):
            for img_p in sorted(cls_dir.rglob("*")):
                if img_p.suffix.lower() in exts:
                    paths.append(img_p)
                    raw_labels.append(cls_dir.name)

    if not paths:
        raise FileNotFoundError(f"No images found under {data_dir}")

    class_names = sorted(set(raw_labels))
    c2i = {c: i for i, c in enumerate(class_names)}
    labels = [c2i[r] for r in raw_labels]
    return paths, labels, class_names


def train_and_evaluate_vision_seed(
    args: argparse.Namespace,
    model_name: str,
    seed: int,
    paths: List[Path],
    labels: List[int],
    num_classes: int,
    train_idx: List[int],
    val_idx: List[int],
    test_idx: List[int],
) -> Dict[str, object]:
    import timm
    import torch
    import torch.nn as nn
    from PIL import Image
    from sklearn.metrics import roc_auc_score
    from torch.utils.data import DataLoader, Dataset
    from torchvision import transforms

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_bf16 = args.precision == "bf16" and torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    use_fp16 = (args.precision == "fp16" or (args.precision == "bf16" and not use_bf16)) and torch.cuda.is_available()
    amp_dtype = torch.bfloat16 if use_bf16 else (torch.float16 if use_fp16 else torch.float32)

    img_size = 224 if "dinov2" not in model_name.lower() else 224
    train_tf = transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.RandomHorizontalFlip(p=0.5),
        transforms.ColorJitter(brightness=0.15, contrast=0.15),
        transforms.ToTensor(),
        transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    ])
    eval_tf = transforms.Compose([
        transforms.Resize((img_size, img_size)),
        transforms.ToTensor(),
        transforms.Normalize(mean=(0.485, 0.456, 0.406), std=(0.229, 0.224, 0.225)),
    ])

    class DHPDataset(Dataset):
        def __init__(self, idxs: List[int], tf):
            self.idxs = idxs
            self.tf = tf

        def __len__(self) -> int:
            return len(self.idxs)

        def __getitem__(self, pos: int):
            i = self.idxs[pos]
            with Image.open(paths[i]) as img:
                x = self.tf(img.convert("RGB"))
            return x, labels[i]

    train_loader = DataLoader(DHPDataset(train_idx, train_tf), batch_size=args.batch_size, shuffle=True, num_workers=args.num_workers)
    val_loader = DataLoader(DHPDataset(val_idx, eval_tf), batch_size=args.eval_batch_size, shuffle=False, num_workers=args.num_workers)
    test_loader = DataLoader(DHPDataset(test_idx, eval_tf), batch_size=args.eval_batch_size, shuffle=False, num_workers=args.num_workers)

    model = timm.create_model(model_name, pretrained=True, num_classes=num_classes).to(device)
    criterion = nn.CrossEntropyLoss(label_smoothing=args.label_smoothing)
    optimizer = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=args.weight_decay)
    scheduler = torch.optim.lr_scheduler.CosineAnnealingLR(optimizer, T_max=max(args.epochs, 1))
    scaler = torch.cuda.amp.GradScaler(enabled=use_fp16)

    @torch.no_grad()
    def get_logits_labels(loader: DataLoader) -> Tuple[np.ndarray, np.ndarray]:
        model.eval()
        all_logits, all_y = [], []
        for x, y in loader:
            x = x.to(device)
            with torch.cuda.amp.autocast(enabled=(use_bf16 or use_fp16), dtype=amp_dtype):
                out = model(x)
            all_logits.append(out.float().cpu().numpy())
            all_y.append(y.numpy())
        return np.concatenate(all_logits, axis=0), np.concatenate(all_y, axis=0)

    best_val_f1 = -1.0
    best_state = None
    t0 = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        loss_sum = 0.0
        for x, y in train_loader:
            optimizer.zero_grad(set_to_none=True)
            x, y = x.to(device), y.to(device)
            with torch.cuda.amp.autocast(enabled=(use_bf16 or use_fp16), dtype=amp_dtype):
                loss = criterion(model(x), y)
            if use_fp16:
                scaler.scale(loss).backward()
                scaler.step(optimizer)
                scaler.update()
            else:
                loss.backward()
                optimizer.step()
            loss_sum += float(loss.item())
        scheduler.step()

        v_logits, v_y = get_logits_labels(val_loader)
        v_pred = np.argmax(v_logits, axis=1)
        v_f1 = compute_macro_f1_np(v_y, v_pred, num_classes)
        if v_f1 > best_val_f1:
            best_val_f1 = v_f1
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        print(f"[{model_name} | Seed {seed} | Ep {epoch:02d}/{args.epochs}] loss={loss_sum/max(len(train_loader),1):.4f} val_macro_f1={v_f1:.4f}")

    if best_state is not None:
        model.load_state_dict(best_state)

    val_logits, val_y = get_logits_labels(val_loader)
    test_logits, test_y = get_logits_labels(test_loader)

    opt_temp = fit_temperature_scaler_np(val_logits, val_y)
    raw_probs = softmax_np(test_logits, temperature=1.0)
    cal_probs = softmax_np(test_logits, temperature=opt_temp)

    raw_cal = compute_ece_mce_brier(raw_probs, test_y, n_bins=15)
    temp_cal = compute_ece_mce_brier(cal_probs, test_y, n_bins=15)
    macro_f1 = compute_macro_f1_np(test_y, np.argmax(raw_probs, axis=1), num_classes)

    try:
        if num_classes == 2:
            auroc = round(float(roc_auc_score(test_y, cal_probs[:, 1])), 6)
        else:
            auroc = round(float(roc_auc_score(test_y, cal_probs, multi_class="ovr", average="macro")), 6)
    except Exception:
        auroc = None

    return {
        "seed": seed,
        "train_seconds": round(time.time() - t0, 2),
        "best_val_macro_f1": best_val_f1,
        "temperature_opt": opt_temp,
        "test_macro_f1": macro_f1,
        "test_auroc": auroc,
        "test_uncalibrated": raw_cal,
        "test_temp_scaled": temp_cal,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Project AASTHA v2: Multi-Seed ConvNeXt-tiny vs. DINOv2-small on DHP with pHash Split Audit"
    )
    ap.add_argument("--data_dir", required=True, help="Root directory of DHP dataset (ImageFolder or CSV).")
    ap.add_argument("--manifest_csv", default=None, help="Optional CSV filename inside data_dir.")
    ap.add_argument(
        "--models",
        nargs="+",
        default=["convnext_tiny.fb_in22k_ft_in1k", "vit_small_patch14_dinov2.lvd142m"],
    )
    ap.add_argument("--seeds", nargs="+", type=int, default=[42, 1337, 2026])
    ap.add_argument("--phash_hamming_thresh", type=int, default=6)
    ap.add_argument("--val_ratio", type=float, default=0.15)
    ap.add_argument("--test_ratio", type=float, default=0.15)
    ap.add_argument("--epochs", type=int, default=15)
    ap.add_argument("--batch_size", type=int, default=32)
    ap.add_argument("--eval_batch_size", type=int, default=64)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--weight_decay", type=float, default=0.01)
    ap.add_argument("--label_smoothing", type=float, default=0.05)
    ap.add_argument("--precision", choices=["bf16", "fp16", "fp32"], default="bf16")
    ap.add_argument("--num_workers", type=int, default=2)
    ap.add_argument("--out", default="dhp_vision_sota_results.json")
    return ap


def main() -> None:
    args = build_arg_parser().parse_args()
    data_dir = Path(args.data_dir)
    paths, labels, class_names = discover_dhp_dataset(data_dir, args.manifest_csv)

    print(f"[pHash Audit] Computing 64-bit perceptual hashes for {len(paths)} images...")
    hashes = [compute_image_dhash64(p) for p in paths]
    cluster_ids = cluster_near_duplicates(hashes, hamming_thresh=args.phash_hamming_thresh)
    n_clusters = len(set(cluster_ids))

    train_idx, val_idx, test_idx = group_stratified_split(
        labels, cluster_ids, val_ratio=args.val_ratio, test_ratio=args.test_ratio, seed=42
    )
    leakage_audit = audit_split_phash_leakage(
        hashes, train_idx, val_idx, test_idx, hamming_thresh=args.phash_hamming_thresh
    )
    assert leakage_audit["total_cross_split_leakage_pairs"] == 0, f"Leakage detected: {leakage_audit}"

    model_results: Dict[str, object] = {}
    for m_name in args.models:
        runs = [
            train_and_evaluate_vision_seed(
                args, m_name, s, paths, labels, len(class_names), train_idx, val_idx, test_idx
            )
            for s in args.seeds
        ]

        def _agg(vals: List[float]) -> Dict[str, float]:
            return {
                "mean": round(statistics.mean(vals), 6),
                "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
            }

        model_results[m_name] = {
            "per_seed": runs,
            "summary": {
                "macro_f1": _agg([r["test_macro_f1"] for r in runs]),
                "accuracy": _agg([r["test_temp_scaled"]["accuracy"] for r in runs]),
                "ece_uncalibrated": _agg([r["test_uncalibrated"]["ece"] for r in runs]),
                "ece_temp_scaled": _agg([r["test_temp_scaled"]["ece"] for r in runs]),
                "brier_uncalibrated": _agg([r["test_uncalibrated"]["brier"] for r in runs]),
                "brier_temp_scaled": _agg([r["test_temp_scaled"]["brier"] for r in runs]),
            },
        }

    payload = {
        "experiment": "AASTHA_DHP_ConvNeXt_vs_DINOv2_v2",
        "class_names": class_names,
        "dataset_audit": {
            "n_images": len(paths),
            "n_unique_clusters": n_clusters,
            "n_near_duplicates_clustered": len(paths) - n_clusters,
            "phash_hamming_thresh": args.phash_hamming_thresh,
            "split_sizes": {"train": len(train_idx), "val": len(val_idx), "test": len(test_idx)},
            "leakage_audit": leakage_audit,
        },
        "seeds": args.seeds,
        "reproducibility": collect_reproducibility_metadata(),
        "models": model_results,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote DHP vision SOTA + calibration results to {out_path}")


if __name__ == "__main__":
    main()
