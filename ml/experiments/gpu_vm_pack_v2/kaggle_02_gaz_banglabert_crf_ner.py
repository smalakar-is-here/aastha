#!/usr/bin/env python3
"""
Project AASTHA — Kaggle / H200 GPU Script 02 (v2)
=================================================
Multi-Seed Gazetteer-Augmented BanglaBERT + Linear-Chain CRF for Bilingual Medical NER.

Author: Swagotam Malakar (Department of Computer Science and Engineering,
        United International University, Dhaka 1212, Bangladesh)
Date:   2026-12-14

Architecture & Objectives (aligned with proposal.md §6 & CLAUDE_VM_EXECUTION_BRIEF.md):
  1. Backbone: `csebuetnlp/banglabert` token representations.
  2. Character/Script Feature Fusion (6 dims per token):
       [bangla_char_ratio, latin_char_ratio, digit_ratio, has_currency_symbol,
        is_title_or_upper, normalized_token_len]
  3. Bangladeshi Medical Gazetteer Soft-Match Vector (4 dims per token):
       [hospital_soft_score, diagnosis_soft_score, medicine_soft_score, location_soft_score]
       derived via exact + fuzzy normalized prefix/edit soft-match against
       `gazetteer_14146.json` (or category-keyed JSON/CSV gazetteer).
  4. Pure-PyTorch Linear-Chain CRF (exact log-partition forward loss + exact
     Viterbi decoding with START/END transitions, zero third-party CRF dependency).
  5. Strict entity-level Precision / Recall / F1 (exact BIO span match) stratified by
     script: `bangla` vs. `latin` vs. `code_mixed`, across 3 seeds (42, 1337, 2026).
  6. Exports full reproducibility metadata + per-seed & mean/std metrics to
     `gaz_banglabert_crf_results.json`.

Usage:
  python3 kaggle_02_gaz_banglabert_crf_ner.py \
      --data_dir /kaggle/input/aastha-biscript-ner \
      --gazetteer ml/data/gazetteer_14146.json \
      --seeds 42 1337 2026 \
      --out gaz_banglabert_crf_results.json
"""

from __future__ import annotations

import argparse
import datetime
import json
import math
import platform
import random
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

import numpy as np


# =============================================================================
# 1. Pure-Python / NumPy Script, Gazetteer & Strict BIO Entity-Level Metrics
# =============================================================================

BANGLA_START = "\u0980"
BANGLA_END = "\u09ff"
CURRENCY_TOKENS = {"৳", "tk", "taka", "bdt", "টাকা", "লক্ষ", "হাজার", "lakh", "lac"}
GAZ_CATEGORIES = ("hospital", "diagnosis", "medicine", "location")


def detect_script_bucket(tokens: Sequence[str]) -> str:
    """
    Classify a sentence or entity span into strict script buckets:
      - 'bangla': >= 80% alphabetic characters are Bangla Unicode [\u0980-\u09FF]
      - 'latin':  >= 80% alphabetic characters are ASCII Latin [A-Za-z]
      - 'code_mixed': mixed Bangla + Latin (or neither dominant)
    """
    bn_chars = 0
    lat_chars = 0
    for tok in tokens:
        for ch in tok:
            if BANGLA_START <= ch <= BANGLA_END:
                bn_chars += 1
            elif ("a" <= ch.lower() <= "z"):
                lat_chars += 1
    total = bn_chars + lat_chars
    if total == 0:
        return "code_mixed"
    bn_ratio = bn_chars / total
    lat_ratio = lat_chars / total
    if bn_ratio >= 0.80:
        return "bangla"
    if lat_ratio >= 0.80:
        return "latin"
    return "code_mixed"


def extract_char_script_features(token: str) -> List[float]:
    """
    6-dim character/script feature vector for a single token:
      [bn_ratio, latin_ratio, digit_ratio, has_currency, is_upper_or_title, norm_len]
    """
    t = token.strip()
    if not t:
        return [0.0, 0.0, 0.0, 0.0, 0.0, 0.0]
    n = len(t)
    bn = sum(1 for c in t if BANGLA_START <= c <= BANGLA_END)
    lat = sum(1 for c in t if "a" <= c.lower() <= "z")
    dig = sum(1 for c in t if c.isdigit() or ("\u09e6" <= c <= "\u09ef"))
    has_curr = 1.0 if (t.lower() in CURRENCY_TOKENS or "৳" in t) else 0.0
    is_cap = 1.0 if (t.istitle() or (t.isupper() and lat > 0)) else 0.0
    norm_len = min(n / 20.0, 1.0)
    return [bn / n, lat / n, dig / n, has_curr, is_cap, norm_len]


def _char_bigrams(s: str) -> Set[str]:
    s = s.strip().lower()
    if len(s) < 2:
        return {s} if s else set()
    return {s[i : i + 2] for i in range(len(s) - 1)}


class MedicalGazetteerMatcher:
    """
    Fast Bangladeshi medical gazetteer soft-matcher supporting exact token/n-gram
    hits (score=1.0) and Dice bigram soft-match (score in [0, 1)) across 4 categories:
    hospital, diagnosis, medicine, location.
    """

    def __init__(self, category_terms: Dict[str, Iterable[str]], max_ngram: int = 4, soft_threshold: float = 0.65):
        self.max_ngram = max_ngram
        self.soft_threshold = soft_threshold
        self.exact_sets: Dict[str, Set[str]] = {}
        self.bigram_index: Dict[str, List[Tuple[str, Set[str]]]] = {}

        for cat in GAZ_CATEGORIES:
            raw_terms = category_terms.get(cat, [])
            norm_terms = sorted({str(x).strip().lower() for x in raw_terms if str(x).strip()})
            self.exact_sets[cat] = set(norm_terms)
            # Keep compact bigram index for unigrams/short terms to stay fast on CPU/GPU prep
            self.bigram_index[cat] = [(t, _char_bigrams(t)) for t in norm_terms if len(t) >= 3]

    @classmethod
    def from_json_file(cls, path: Optional[str]) -> "MedicalGazetteerMatcher":
        if not path or not Path(path).exists():
            return cls({c: [] for c in GAZ_CATEGORIES})
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if isinstance(data, dict):
            mapping = {
                "hospital": data.get("hospital", data.get("hospitals", data.get("ORG", []))),
                "diagnosis": data.get("diagnosis", data.get("diagnoses", data.get("diseases", []))),
                "medicine": data.get("medicine", data.get("medicines", data.get("drugs", []))),
                "location": data.get("location", data.get("locations", data.get("districts", []))),
            }
            return cls(mapping)
        if isinstance(data, list):
            # Flat list fallback -> treat as general medical/hospital terms
            return cls({"hospital": data, "diagnosis": [], "medicine": [], "location": []})
        return cls({c: [] for c in GAZ_CATEGORIES})

    def score_tokens(self, tokens: Sequence[str]) -> np.ndarray:
        """
        Return float32 matrix of shape (len(tokens), 4) with soft-match scores in [0, 1].
        """
        n = len(tokens)
        feats = np.zeros((n, len(GAZ_CATEGORIES)), dtype=np.float32)
        low_toks = [t.strip().lower() for t in tokens]

        # 1. Exact n-gram span matches
        for c_idx, cat in enumerate(GAZ_CATEGORIES):
            ex_set = self.exact_sets[cat]
            if not ex_set:
                continue
            for i in range(n):
                for span_len in range(1, min(self.max_ngram, n - i) + 1):
                    phrase = " ".join(low_toks[i : i + span_len])
                    if phrase in ex_set:
                        feats[i : i + span_len, c_idx] = 1.0

        # 2. Soft Dice bigram match for unmatched tokens of length >= 4
        for i, tok in enumerate(low_toks):
            if len(tok) < 4:
                continue
            tok_bg = _char_bigrams(tok)
            if not tok_bg:
                continue
            for c_idx, cat in enumerate(GAZ_CATEGORIES):
                if feats[i, c_idx] >= 1.0:
                    continue
                best = 0.0
                for term, term_bg in self.bigram_index[cat]:
                    if abs(len(term) - len(tok)) > 4:
                        continue
                    inter = len(tok_bg & term_bg)
                    if inter == 0:
                        continue
                    dice = (2.0 * inter) / (len(tok_bg) + len(term_bg))
                    if dice > best:
                        best = dice
                if best >= self.soft_threshold:
                    feats[i, c_idx] = float(best)
        return feats


def build_token_side_features(tokens: Sequence[str], matcher: MedicalGazetteerMatcher) -> np.ndarray:
    """Concatenate 6-dim char/script features + 4-dim gazetteer soft-match -> (T, 10)."""
    char_f = np.asarray([extract_char_script_features(t) for t in tokens], dtype=np.float32)
    if len(tokens) == 0:
        return np.zeros((0, 10), dtype=np.float32)
    gaz_f = matcher.score_tokens(tokens)
    return np.concatenate([char_f, gaz_f], axis=-1)


def extract_bio_spans(labels: Sequence[str]) -> Set[Tuple[str, int, int]]:
    """
    Extract strict entity spans (entity_type, start_idx, end_idx_exclusive) from BIO tags.
    """
    spans: Set[Tuple[str, int, int]] = set()
    cur_type: Optional[str] = None
    cur_start: int = -1

    for idx, tag in enumerate(labels):
        if tag.startswith("B-"):
            if cur_type is not None:
                spans.add((cur_type, cur_start, idx))
            cur_type = tag[2:]
            cur_start = idx
        elif tag.startswith("I-"):
            ent_type = tag[2:]
            if cur_type == ent_type:
                continue
            if cur_type is not None:
                spans.add((cur_type, cur_start, idx))
            # Recover malformed I- as new span start
            cur_type = ent_type
            cur_start = idx
        else:
            if cur_type is not None:
                spans.add((cur_type, cur_start, idx))
                cur_type = None
                cur_start = -1
    if cur_type is not None:
        spans.add((cur_type, cur_start, len(labels)))
    return spans


def compute_strict_entity_f1(
    pred_seqs: Sequence[Sequence[str]],
    gold_seqs: Sequence[Sequence[str]],
    token_seqs: Optional[Sequence[Sequence[str]]] = None,
) -> Dict[str, object]:
    """
    Compute strict entity-level Precision, Recall, Micro-F1, Macro-F1, per-entity F1,
    and strict script-stratified F1 (Bangla vs. Latin vs. Code-Mixed).
    """
    tp_by_type: Dict[str, int] = defaultdict(int)
    fp_by_type: Dict[str, int] = defaultdict(int)
    fn_by_type: Dict[str, int] = defaultdict(int)

    script_counts: Dict[str, Dict[str, int]] = {
        s: {"tp": 0, "fp": 0, "fn": 0, "n_sentences": 0}
        for s in ("bangla", "latin", "code_mixed")
    }

    for i, (p_seq, g_seq) in enumerate(zip(pred_seqs, gold_seqs)):
        p_spans = extract_bio_spans(p_seq)
        g_spans = extract_bio_spans(g_seq)

        for sp in p_spans & g_spans:
            tp_by_type[sp[0]] += 1
        for sp in p_spans - g_spans:
            fp_by_type[sp[0]] += 1
        for sp in g_spans - p_spans:
            fn_by_type[sp[0]] += 1

        if token_seqs is not None:
            bucket = detect_script_bucket(token_seqs[i])
            script_counts[bucket]["n_sentences"] += 1
            script_counts[bucket]["tp"] += len(p_spans & g_spans)
            script_counts[bucket]["fp"] += len(p_spans - g_spans)
            script_counts[bucket]["fn"] += len(g_spans - p_spans)

    def _prf(tp: int, fp: int, fn: int) -> Dict[str, float]:
        prec = tp / (tp + fp) if (tp + fp) > 0 else 0.0
        rec = tp / (tp + fn) if (tp + fn) > 0 else 0.0
        f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0
        return {
            "precision": round(prec, 6),
            "recall": round(rec, 6),
            "f1": round(f1, 6),
            "support": int(tp + fn),
        }

    all_types = sorted(set(tp_by_type) | set(fp_by_type) | set(fn_by_type))
    per_entity = {t: _prf(tp_by_type[t], fp_by_type[t], fn_by_type[t]) for t in all_types}
    tot_tp = sum(tp_by_type.values())
    tot_fp = sum(fp_by_type.values())
    tot_fn = sum(fn_by_type.values())
    micro = _prf(tot_tp, tot_fp, tot_fn)
    macro_f1 = round(statistics.mean([v["f1"] for v in per_entity.values()]), 6) if per_entity else 0.0

    by_script = {}
    for s, cnts in script_counts.items():
        m = _prf(cnts["tp"], cnts["fp"], cnts["fn"])
        m["n_sentences"] = cnts["n_sentences"]
        by_script[s] = m

    return {
        "micro_precision": micro["precision"],
        "micro_recall": micro["recall"],
        "micro_f1": micro["f1"],
        "macro_f1": macro_f1,
        "per_entity": per_entity,
        "by_script": by_script,
    }


def viterbi_decode_np(
    emissions: np.ndarray,
    transitions: np.ndarray,
    start_transitions: np.ndarray,
    end_transitions: np.ndarray,
) -> List[int]:
    """
    Pure-NumPy exact Viterbi decoder for unit testing and CPU inference.
    emissions: (T, C), transitions: (C, C) where transitions[i, j] = score(i -> j).
    """
    seq_len, num_tags = emissions.shape
    if seq_len == 0:
        return []
    dp = np.zeros((seq_len, num_tags), dtype=np.float64)
    backptr = np.zeros((seq_len, num_tags), dtype=np.int64)
    dp[0] = start_transitions + emissions[0]

    for t in range(1, seq_len):
        scores = dp[t - 1][:, None] + transitions + emissions[t][None, :]
        backptr[t] = np.argmax(scores, axis=0)
        dp[t] = np.max(scores, axis=0)

    last_scores = dp[seq_len - 1] + end_transitions
    best_last = int(np.argmax(last_scores))
    path = [best_last]
    for t in range(seq_len - 1, 0, -1):
        best_last = int(backptr[t, best_last])
        path.append(best_last)
    path.reverse()
    return path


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
    for pkg in ("torch", "transformers"):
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
# 2. PyTorch Linear-Chain CRF + Gazetteer-Augmented BanglaBERT Model
# =============================================================================

def build_torch_models():
    import torch
    import torch.nn as nn
    from transformers import AutoModel

    class LinearChainCRF(nn.Module):
        """Self-contained exact PyTorch Linear-Chain CRF."""

        def __init__(self, num_tags: int):
            super().__init__()
            self.num_tags = num_tags
            self.start_transitions = nn.Parameter(torch.empty(num_tags))
            self.end_transitions = nn.Parameter(torch.empty(num_tags))
            self.transitions = nn.Parameter(torch.empty(num_tags, num_tags))
            nn.init.uniform_(self.start_transitions, -0.1, 0.1)
            nn.init.uniform_(self.end_transitions, -0.1, 0.1)
            nn.init.uniform_(self.transitions, -0.1, 0.1)

        def forward(self, emissions: torch.Tensor, tags: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
            """Return mean negative log-likelihood over batch."""
            log_num = self._compute_gold_score(emissions, tags, mask)
            log_den = self._compute_log_partition(emissions, mask)
            return (log_den - log_num).mean()

        def _compute_gold_score(self, emissions: torch.Tensor, tags: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
            bsz, seq_len, _ = emissions.shape
            mask_f = mask.float()
            safe_tags = tags.clamp(min=0)
            score = self.start_transitions[safe_tags[:, 0]]
            score = score + emissions[torch.arange(bsz, device=emissions.device), 0, safe_tags[:, 0]]
            for t in range(1, seq_len):
                emit_t = emissions[torch.arange(bsz, device=emissions.device), t, safe_tags[:, t]]
                trans_t = self.transitions[safe_tags[:, t - 1], safe_tags[:, t]]
                score = score + (emit_t + trans_t) * mask_f[:, t]
            seq_ends = mask.long().sum(dim=1) - 1
            last_tags = safe_tags[torch.arange(bsz, device=emissions.device), seq_ends]
            score = score + self.end_transitions[last_tags]
            return score

        def _compute_log_partition(self, emissions: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
            _, seq_len, _ = emissions.shape
            score = self.start_transitions + emissions[:, 0]
            for t in range(1, seq_len):
                broadcast_score = score.unsqueeze(2)
                broadcast_emit = emissions[:, t].unsqueeze(1)
                next_score = broadcast_score + self.transitions + broadcast_emit
                next_score = torch.logsumexp(next_score, dim=1)
                score = torch.where(mask[:, t].unsqueeze(1), next_score, score)
            score = score + self.end_transitions
            return torch.logsumexp(score, dim=1)

        @torch.no_grad()
        def decode(self, emissions: torch.Tensor, mask: torch.Tensor) -> List[List[int]]:
            bsz, seq_len, _ = emissions.shape
            score = self.start_transitions + emissions[:, 0]
            history: List[torch.Tensor] = []
            for t in range(1, seq_len):
                broadcast_score = score.unsqueeze(2) + self.transitions
                best_score, best_idx = broadcast_score.max(dim=1)
                next_score = best_score + emissions[:, t]
                score = torch.where(mask[:, t].unsqueeze(1), next_score, score)
                history.append(best_idx)
            score = score + self.end_transitions
            seq_ends = mask.long().sum(dim=1) - 1

            best_paths: List[List[int]] = []
            for b in range(bsz):
                end_t = int(seq_ends[b].item())
                best_tag = int(score[b].argmax().item())
                path = [best_tag]
                for hist_t in reversed(history[:end_t]):
                    best_tag = int(hist_t[b, best_tag].item())
                    path.append(best_tag)
                path.reverse()
                best_paths.append(path)
            return best_paths

    class GazetteerBanglaBERTCRF(nn.Module):
        def __init__(self, backbone_name: str, num_labels: int, side_dim: int = 10, dropout: float = 0.15):
            super().__init__()
            self.encoder = AutoModel.from_pretrained(backbone_name)
            hid = self.encoder.config.hidden_size
            self.side_proj = nn.Sequential(
                nn.Linear(side_dim, 32),
                nn.LayerNorm(32),
                nn.GELU(),
                nn.Dropout(dropout),
            )
            self.dropout = nn.Dropout(dropout)
            self.classifier = nn.Linear(hid + 32, num_labels)
            self.crf = LinearChainCRF(num_labels)

        def emissions(self, input_ids: torch.Tensor, attention_mask: torch.Tensor, side_feats: torch.Tensor) -> torch.Tensor:
            h = self.encoder(input_ids=input_ids, attention_mask=attention_mask).last_hidden_state
            s = self.side_proj(side_feats)
            return self.classifier(torch.cat([self.dropout(h), s], dim=-1))

        def forward(
            self,
            input_ids: torch.Tensor,
            attention_mask: torch.Tensor,
            side_feats: torch.Tensor,
            labels: Optional[torch.Tensor] = None,
        ):
            emit = self.emissions(input_ids, attention_mask, side_feats)
            crf_mask = attention_mask.bool()
            if labels is not None:
                loss = self.crf(emit, labels, crf_mask)
                return loss, emit
            return self.crf.decode(emit, crf_mask)

    return LinearChainCRF, GazetteerBanglaBERTCRF


def load_ner_jsonl(path: Path) -> List[Dict[str, List[str]]]:
    """
    Load JSONL NER split with fields: {"tokens": [...], "labels": [...]}.
    """
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if not line.strip():
                continue
            obj = json.loads(line)
            rows.append({"tokens": list(obj["tokens"]), "labels": list(obj["labels"])})
    return rows


def train_and_evaluate_seed(
    args: argparse.Namespace,
    seed: int,
    train_data: List[Dict[str, List[str]]],
    val_data: List[Dict[str, List[str]]],
    test_data: List[Dict[str, List[str]]],
    label2id: Dict[str, int],
    id2label: Dict[int, str],
    matcher: MedicalGazetteerMatcher,
) -> Dict[str, object]:
    import torch
    from torch.utils.data import DataLoader, Dataset
    from transformers import AutoTokenizer, get_linear_schedule_with_warmup

    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)

    device = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    use_bf16 = args.precision == "bf16" and torch.cuda.is_available() and torch.cuda.is_bf16_supported()
    use_fp16 = (args.precision == "fp16" or (args.precision == "bf16" and not use_bf16)) and torch.cuda.is_available()
    amp_dtype = torch.bfloat16 if use_bf16 else (torch.float16 if use_fp16 else torch.float32)

    tokenizer = AutoTokenizer.from_pretrained(args.backbone)
    _, GazetteerBanglaBERTCRF = build_torch_models()
    model = GazetteerBanglaBERTCRF(
        backbone_name=args.backbone,
        num_labels=len(label2id),
        side_dim=10,
        dropout=args.dropout,
    ).to(device)

    class NERDataset(Dataset):
        def __init__(self, rows: List[Dict[str, List[str]]]):
            self.rows = rows

        def __len__(self) -> int:
            return len(self.rows)

        def __getitem__(self, idx: int):
            r = self.rows[idx]
            toks, labs = r["tokens"], r["labels"]
            side = build_token_side_features(toks, matcher)
            enc = tokenizer(
                toks,
                is_split_into_words=True,
                truncation=True,
                max_length=args.max_len,
                padding="max_length",
                return_tensors="pt",
            )
            word_ids = enc.word_ids(batch_index=0)
            aligned_labels = np.full(args.max_len, label2id["O"], dtype=np.int64)
            aligned_side = np.zeros((args.max_len, 10), dtype=np.float32)
            word_first_pos: List[int] = []
            seen_w: Set[int] = set()
            for pos, wid in enumerate(word_ids):
                if wid is None:
                    continue
                aligned_side[pos] = side[wid]
                if wid not in seen_w:
                    seen_w.add(wid)
                    aligned_labels[pos] = label2id.get(labs[wid], label2id["O"])
                    word_first_pos.append(pos)
                else:
                    # Propagate I- tag for continuation subwords
                    base_tag = labs[wid]
                    if base_tag.startswith("B-"):
                        cont_tag = "I-" + base_tag[2:]
                        aligned_labels[pos] = label2id.get(cont_tag, label2id.get(base_tag, label2id["O"]))
                    else:
                        aligned_labels[pos] = label2id.get(base_tag, label2id["O"])

            return {
                "input_ids": enc["input_ids"].squeeze(0),
                "attention_mask": enc["attention_mask"].squeeze(0),
                "side_feats": torch.tensor(aligned_side, dtype=torch.float32),
                "labels": torch.tensor(aligned_labels, dtype=torch.long),
                "word_first_pos": word_first_pos,
                "orig_tokens": toks,
                "orig_labels": labs,
            }

    def collate_fn(batch):
        return {
            "input_ids": torch.stack([b["input_ids"] for b in batch]),
            "attention_mask": torch.stack([b["attention_mask"] for b in batch]),
            "side_feats": torch.stack([b["side_feats"] for b in batch]),
            "labels": torch.stack([b["labels"] for b in batch]),
            "word_first_pos": [b["word_first_pos"] for b in batch],
            "orig_tokens": [b["orig_tokens"] for b in batch],
            "orig_labels": [b["orig_labels"] for b in batch],
        }

    train_loader = DataLoader(NERDataset(train_data), batch_size=args.batch_size, shuffle=True, collate_fn=collate_fn)
    val_loader = DataLoader(NERDataset(val_data), batch_size=args.eval_batch_size, shuffle=False, collate_fn=collate_fn)
    test_loader = DataLoader(NERDataset(test_data), batch_size=args.eval_batch_size, shuffle=False, collate_fn=collate_fn)

    # Higher LR for CRF + fusion head than pretrained encoder
    encoder_params = list(model.encoder.parameters())
    head_params = list(model.side_proj.parameters()) + list(model.classifier.parameters()) + list(model.crf.parameters())
    optimizer = torch.optim.AdamW(
        [
            {"params": encoder_params, "lr": args.lr},
            {"params": head_params, "lr": args.lr * 10.0},
        ],
        weight_decay=args.weight_decay,
    )
    total_steps = max(len(train_loader) * args.epochs, 1)
    scheduler = get_linear_schedule_with_warmup(optimizer, int(0.1 * total_steps), total_steps)
    scaler = torch.cuda.amp.GradScaler(enabled=use_fp16)

    @torch.no_grad()
    def eval_loader(loader: DataLoader) -> Dict[str, object]:
        model.eval()
        pred_seqs, gold_seqs, tok_seqs = [], [], []
        for batch in loader:
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            side_feats = batch["side_feats"].to(device)
            with torch.cuda.amp.autocast(enabled=(use_bf16 or use_fp16), dtype=amp_dtype):
                decoded = model(input_ids=input_ids, attention_mask=attention_mask, side_feats=side_feats)
            for b_idx, path in enumerate(decoded):
                w_pos = batch["word_first_pos"][b_idx]
                orig_l = batch["orig_labels"][b_idx]
                orig_t = batch["orig_tokens"][b_idx]
                pred_tags = [id2label[path[p]] if p < len(path) else "O" for p in w_pos]
                # Pad if sentence truncated
                if len(pred_tags) < len(orig_l):
                    pred_tags.extend(["O"] * (len(orig_l) - len(pred_tags)))
                pred_seqs.append(pred_tags[: len(orig_l)])
                gold_seqs.append(orig_l)
                tok_seqs.append(orig_t)
        return compute_strict_entity_f1(pred_seqs, gold_seqs, tok_seqs)

    best_val_f1 = -1.0
    best_state = None
    t0 = time.time()

    for epoch in range(1, args.epochs + 1):
        model.train()
        total_loss = 0.0
        for batch in train_loader:
            optimizer.zero_grad(set_to_none=True)
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            side_feats = batch["side_feats"].to(device)
            labels = batch["labels"].to(device)
            with torch.cuda.amp.autocast(enabled=(use_bf16 or use_fp16), dtype=amp_dtype):
                loss, _ = model(input_ids=input_ids, attention_mask=attention_mask, side_feats=side_feats, labels=labels)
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
            total_loss += float(loss.item())

        val_m = eval_loader(val_loader)
        if val_m["macro_f1"] > best_val_f1:
            best_val_f1 = val_m["macro_f1"]
            best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        print(
            f"[Seed {seed} | Ep {epoch:02d}/{args.epochs}] "
            f"loss={total_loss / max(len(train_loader), 1):.4f} "
            f"val_macro_f1={val_m['macro_f1']:.4f} val_micro_f1={val_m['micro_f1']:.4f}"
        )

    if best_state is not None:
        model.load_state_dict(best_state)

    test_metrics = eval_loader(test_loader)
    return {
        "seed": seed,
        "train_seconds": round(time.time() - t0, 2),
        "best_val_macro_f1": round(best_val_f1, 6),
        "test_metrics": test_metrics,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        description="Project AASTHA v2: Gazetteer-Augmented BanglaBERT + Linear-Chain CRF"
    )
    ap.add_argument("--backbone", default="csebuetnlp/banglabert")
    ap.add_argument("--data_dir", required=True, help="Directory containing train.jsonl, val.jsonl, test.jsonl")
    ap.add_argument("--gazetteer", default="ml/data/gazetteer_14146.json")
    ap.add_argument("--seeds", nargs="+", type=int, default=[42, 1337, 2026])
    ap.add_argument("--epochs", type=int, default=8)
    ap.add_argument("--batch_size", type=int, default=16)
    ap.add_argument("--eval_batch_size", type=int, default=32)
    ap.add_argument("--max_len", type=int, default=256)
    ap.add_argument("--lr", type=float, default=3e-5)
    ap.add_argument("--weight_decay", type=float, default=0.01)
    ap.add_argument("--dropout", type=float, default=0.15)
    ap.add_argument("--precision", choices=["bf16", "fp16", "fp32"], default="bf16")
    ap.add_argument("--out", default="gaz_banglabert_crf_results.json")
    return ap


def main() -> None:
    args = build_arg_parser().parse_args()
    data_dir = Path(args.data_dir)
    train_data = load_ner_jsonl(data_dir / "train.jsonl")
    val_data = load_ner_jsonl(data_dir / "val.jsonl")
    test_data = load_ner_jsonl(data_dir / "test.jsonl")

    all_labels = sorted({l for r in (train_data + val_data) for l in r["labels"]})
    if "O" not in all_labels:
        all_labels = ["O"] + all_labels
    else:
        all_labels = ["O"] + [l for l in all_labels if l != "O"]
    label2id = {l: i for i, l in enumerate(all_labels)}
    id2label = {i: l for l, i in label2id.items()}

    matcher = MedicalGazetteerMatcher.from_json_file(args.gazetteer)
    per_seed = [
        train_and_evaluate_seed(args, s, train_data, val_data, test_data, label2id, id2label, matcher)
        for s in args.seeds
    ]

    def _agg(vals: List[float]) -> Dict[str, float]:
        return {
            "mean": round(statistics.mean(vals), 6),
            "std": round(statistics.stdev(vals), 6) if len(vals) > 1 else 0.0,
        }

    summary = {
        "micro_f1": _agg([r["test_metrics"]["micro_f1"] for r in per_seed]),
        "macro_f1": _agg([r["test_metrics"]["macro_f1"] for r in per_seed]),
        "by_script_f1": {
            sc: _agg([r["test_metrics"]["by_script"][sc]["f1"] for r in per_seed])
            for sc in ("bangla", "latin", "code_mixed")
        },
    }

    payload = {
        "experiment": "AASTHA_Gazetteer_BanglaBERT_CRF_NER_v2",
        "backbone": args.backbone,
        "gazetteer_path": args.gazetteer,
        "seeds": args.seeds,
        "num_labels": len(label2id),
        "reproducibility": collect_reproducibility_metadata(),
        "per_seed": per_seed,
        "summary": summary,
    }
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote Gazetteer-BanglaBERT-CRF results to {out_path}")


if __name__ == "__main__":
    main()
